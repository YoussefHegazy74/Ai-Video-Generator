#!/usr/bin/env python
"""Render premium visual prototypes and text-integrity evidence.

No narration, TTS, or production video is generated here. Each prototype is a
single deterministic frame at full 960x540 output resolution, built through the
same planner and renderer used by the premium narrated pilots.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from PIL import Image, ImageDraw, ImageFont  # noqa: E402

from ai_video_generator.integrations.deterministic_whiteboard_provider import (  # noqa: E402
    DeterministicWhiteboardProvider,
)
from ai_video_generator.integrations.visual_storytelling import (  # noqa: E402
    build_premium_composition_visual,
)
from ai_video_generator.video.generation_contract import SceneSpec  # noqa: E402


@dataclass(frozen=True, slots=True)
class Prototype:
    key: str
    kind: str
    title_en: str
    title_ar: str
    excerpt_en: str
    excerpt_ar: str


PROTOTYPES = (
    Prototype(
        "01-concept",
        "concept",
        "Concept introduction",
        "مقدمة مفهوم",
        "Artificial Intelligence is the broad goal of building systems that can do things that normally require human intelligence.",
        "أهلاً بيكم في درس النهارده. هنبدأ من الأول خالص: يعني إيه Artificial Intelligence، ويعني إيه Machine Learning؟",
    ),
    Prototype(
        "02-network",
        "network",
        "Technical diagram",
        "رسم تقني",
        "A neural network passes input features through hidden layers, where each unit multiplies its inputs by weights and adds a bias.",
        "الـ Neural Network بتاخد الـ Features، تعديها على Hidden Layers، وكل Unit بيضرب الـ Inputs في الـ Weights ويضيف الـ Bias.",
    ),
    Prototype(
        "03-workflow",
        "workflow",
        "Workflow",
        "سير العمل",
        "A complete workflow starts with problem definition. Decide what the model will predict, who will use the prediction, and which errors are acceptable.",
        "الـ Workflow الكامل بيبدأ بتعريف المشكلة. حدد الـ Model هيتوقع إيه، مين هيستخدم التوقع، وإيه الأخطاء المقبولة.",
    ),
    Prototype(
        "04-chart",
        "loss_curve",
        "Chart / graph",
        "رسم بياني",
        "A training loss that keeps falling while validation loss rises is a sign of overfitting. A curve that never reaches a low error may indicate underfitting.",
        "منحنى التدريب أداة تشخيص. لو Training Loss بينزل باستمرار والـ Validation Loss بيطلع، دي علامة Overfitting.",
    ),
    Prototype(
        "05-comparison",
        "comparison",
        "Comparison",
        "مقارنة",
        "Regression predicts a continuous number, such as a house price, while classification predicts a category, such as spam or not spam.",
        "الـ Regression بيتوقع رقم مستمر زي سعر البيت، لكن الـ Classification بيتوقع فئة زي Spam أو Not Spam.",
    ),
    Prototype(
        "06-metric",
        "confusion",
        "Metric explanation",
        "شرح مقياس",
        "Consider a spam filter with one hundred emails. The model predicts spam for twenty emails. Fifteen of them are spam and five are false alarms.",
        "خلينا نحسب Confusion Matrix لمثال Spam. عندنا 100 إيميل. الـ Model قال Spam على 20 إيميل. 15 منهم Spam فعلاً و5 غلط.",
    ),
    Prototype(
        "07-long-text",
        "long_text",
        "Long text explanation",
        "شرح نص طويل",
        "The evaluation plan should match the decision the model supports. Report the metric, the number of examples, the subgroup results, and the cost of different errors. A single score rarely captures operational risk.",
        "التقييم الجيد بيجمع أكثر من رقم: Confusion Matrix وSubgroups وCalibration وفحص يدوي للأخطاء. لازم نفهم تكلفة كل نوع خطأ، ونشوف النتائج على مجموعات مختلفة، مش المتوسط بس.",
    ),
    Prototype(
        "08-terminology",
        "workflow",
        "Technical terminology",
        "مصطلحات مختلطة",
        "In Python, scikit-learn provides a consistent interface. A typical regression example creates a train-test split, fits a model, and predicts on the test set.",
        "في Python، scikit-learn بيوفر Interface موحد. مثال Regression عادةً بيعمل Train-Test Split، يfit Model زي LinearRegression، ويتوقع على Test Set.",
    ),
)


def _scene(prototype: Prototype, language: str) -> SceneSpec:
    arabic = language.startswith("ar")
    excerpt = prototype.excerpt_ar if arabic else prototype.excerpt_en
    title = prototype.title_ar if arabic else prototype.title_en
    visual = build_premium_composition_visual(
        prototype.kind,
        language=language,
        excerpt=excerpt,
        duration=14.0,
        scene_id=prototype.key,
    )
    return SceneSpec(
        scene_id=prototype.key,
        scene_index=0,
        title=title,
        learning_objective=f"Review premium {prototype.kind} visual quality.",
        narration=excerpt,
        speech_narration=excerpt,
        narration_segments=[
            {
                "segment_id": "seg-1",
                "text": excerpt,
                "speech_text": excerpt,
                "visual_text": excerpt,
                "estimated_duration_seconds": 14.0,
            }
        ],
        visual=visual,
        target_duration_seconds=14.0,
        language=language,
    )


def _contact_sheet(
    rows: list[dict[str, object]], destination: Path, language: str
) -> None:
    width, height = 480, 270
    sheet = Image.new("RGB", (2 * width, 4 * (height + 24)), (255, 255, 255))
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.truetype(
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 14
    )
    for index, row in enumerate(rows):
        image = Image.open(ROOT / str(row["path"])).convert("RGB")
        x = (index % 2) * width
        y = (index // 2) * (height + 24)
        sheet.paste(image.resize((width, height)), (x, y))
        draw.text(
            (x + 6, y + height + 5),
            f"{language}  {row['key']}  |  {row['title']}",
            fill=(15, 23, 42),
            font=font,
        )
    destination.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(destination)


def _before_after(rows: list[dict[str, object]], destination: Path) -> None:
    """Pair real baseline frames with the closest premium prototype."""
    baseline = {
        "01-concept": ROOT / "artifacts/premium_visual_upgrade/audit/detail_en/en_60.png",
        "03-workflow": ROOT / "artifacts/premium_visual_upgrade/audit/detail_en/en_1590.png",
        "05-comparison": ROOT / "artifacts/premium_visual_upgrade/audit/detail_en/en_780.png",
        "06-metric": ROOT / "artifacts/premium_visual_upgrade/audit/detail_en/en_1140.png",
    }
    premium = {str(row["key"]): ROOT / str(row["path"]) for row in rows}
    width, height = 480, 270
    sheet = Image.new("RGB", (2 * width, len(baseline) * (height + 28)), (255, 255, 255))
    draw = ImageDraw.Draw(sheet)
    for index, (key, baseline_path) in enumerate(baseline.items()):
        if not baseline_path.is_file() or key not in premium:
            continue
        left = Image.open(baseline_path).convert("RGB")
        right = Image.open(premium[key]).convert("RGB")
        y = index * (height + 28)
        sheet.paste(left.resize((width, height)), (0, y))
        sheet.paste(right.resize((width, height)), (width, y))
        draw.text((6, y + height + 6), f"BEFORE  {key}", fill=(120, 20, 20))
        draw.text((width + 6, y + height + 6), f"PREMIUM  {key}", fill=(20, 90, 50))
    destination.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(destination)


def _write_integrity(records: list[dict[str, object]], destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    lines = ["# Premium Text Integrity Audit", ""]
    text_records = [r for r in records if r.get("kind") != "label"]
    label_records = [r for r in records if r.get("kind") == "label"]
    missing = [r for r in label_records if not r.get("fits")]
    lines.extend(
        [
            f"- Text blocks checked: {len(text_records)}",
            f"- Labels checked: {len(label_records)}",
            f"- Missing labels: {len(missing)}",
            f"- Minimum text font size: {min((r.get('font_size') or 0) for r in text_records) if text_records else 'n/a'} px (render scale)",
            f"- Ellipsis in audited strings: {any('…' in str(r.get('text') or '') for r in text_records)}",
            "",
            "All audited text is rendered through the premium strict-fit path; an",
            "overflow raises before a frame is produced.",
        ]
    )
    if missing:
        lines.append("")
        lines.append("## Missing labels")
        for record in missing:
            lines.append(
                f"- `{record.get('action_id')}`: {record.get('label')!r} "
                f"({record.get('reason')})"
            )
    destination.with_suffix(".md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        default=str(ROOT / "artifacts/premium_visual_upgrade/prototypes"),
    )
    args = parser.parse_args(argv)
    output = Path(args.output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    ffmpeg = subprocess.run(
        ["bash", "-lc", "command -v ffmpeg"],
        capture_output=True,
        text=True,
    ).stdout.strip()
    ffprobe = subprocess.run(
        ["bash", "-lc", "command -v ffprobe"],
        capture_output=True,
        text=True,
    ).stdout.strip()
    if not ffmpeg or not ffprobe:
        raise SystemExit("ffmpeg and ffprobe are required")
    from ai_video_generator.video.media_probe import FFmpegTools

    provider = DeterministicWhiteboardProvider(
        FFmpegTools(ffmpeg, ffprobe),
        None,
        width=960,
        height=540,
        fps=15,
        premium_visuals=True,
    )
    manifest: dict[str, object] = {"prototypes": {}, "languages": {}}
    for language in ("en", "ar-EG"):
        language_dir = output / language
        language_dir.mkdir(parents=True, exist_ok=True)
        rows = []
        records = []
        for prototype in PROTOTYPES:
            scene = _scene(prototype, language)
            image = provider._render_frame(scene, 0.98)
            image_path = language_dir / f"{prototype.key}.png"
            image.save(image_path)
            scene_records = provider.audit_scene_text(scene)
            for record in scene_records:
                record["prototype"] = prototype.key
            records.extend(scene_records)
            rows.append(
                {
                    "key": prototype.key,
                    "kind": prototype.kind,
                    "title": prototype.title_ar if language.startswith("ar") else prototype.title_en,
                    "path": str(image_path.relative_to(ROOT)),
                    "text_records": len(
                        [r for r in scene_records if r.get("kind") != "label"]
                    ),
                    "label_records": len(
                        [r for r in scene_records if r.get("kind") == "label"]
                    ),
                    "missing_labels": len(
                        [
                            r
                            for r in scene_records
                            if r.get("kind") == "label" and not r.get("fits")
                        ]
                    ),
                }
            )
        _contact_sheet(rows, output / f"{language}_contact_sheet.png", language)
        _write_integrity(records, output / f"{language}_text_integrity.json")
        manifest["languages"][language] = {
            "contact_sheet": str(
                (output / f"{language}_contact_sheet.png").relative_to(ROOT)
            ),
            "text_integrity": str(
                (output / f"{language}_text_integrity.json").relative_to(ROOT)
            ),
            "prototypes": rows,
        }
    _before_after(
        manifest["languages"]["en"]["prototypes"],  # type: ignore[index]
        output / "before_after_comparison.png",
    )
    (output / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps({"output": str(output)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
