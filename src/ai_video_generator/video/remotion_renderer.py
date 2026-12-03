"""Local Remotion renderer integration."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from ..core.settings import Settings


class RenderError(RuntimeError):
    pass


class RemotionRenderer:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def render(
        self,
        *,
        props_path: Path,
        public_dir: Path,
        output_path: Path,
        log_path: Path,
    ) -> None:
        props_path = props_path.resolve()
        public_dir = public_dir.resolve()
        output_path = output_path.resolve()
        log_path = log_path.resolve()
        project = self._settings.remotion_project_dir.resolve()
        entry = project / "render.mjs"
        if not self._settings.node_bin.is_file():
            raise RenderError(f"Node.js executable not found: {self._settings.node_bin}")
        if not entry.is_file():
            raise RenderError(f"Remotion render entry not found: {entry}")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.parent.mkdir(parents=True, exist_ok=True)

        env = dict(os.environ)
        env["CHROME_EXECUTABLE"] = str(self._settings.chrome_executable)
        env["REMOTION_BROWSER_EXECUTABLE"] = str(self._settings.chrome_executable)
        command = [
            str(self._settings.node_bin),
            str(entry),
            str(props_path),
            str(output_path),
            str(public_dir),
        ]
        with log_path.open("w", encoding="utf-8") as log:
            log.write("$ " + " ".join(command) + "\n")
            log.flush()
            process = subprocess.Popen(
                command,
                cwd=str(project),
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            assert process.stdout is not None
            for line in process.stdout:
                log.write(line)
                log.flush()
                print(line.rstrip(), flush=True)
            return_code = process.wait()
        if return_code != 0:
            raise RenderError(
                f"Remotion render failed with exit code {return_code}. "
                f"See {log_path}"
            )
        if not output_path.is_file() or output_path.stat().st_size < 100_000:
            raise RenderError(
                f"Remotion did not produce a usable MP4 at {output_path}"
            )


__all__ = ["RemotionRenderer", "RenderError"]
