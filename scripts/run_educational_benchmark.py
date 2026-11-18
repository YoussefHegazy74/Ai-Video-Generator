#!/usr/bin/env python
"""Run the versioned educational benchmark and emit JSON/Markdown evidence."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from ai_video_generator.education.benchmark import (  # noqa: E402
    BenchmarkError,
    default_benchmark_dir,
    load_benchmark_suite,
)
from ai_video_generator.education.runner import (  # noqa: E402
    benchmark_run_id,
    build_summary,
    evaluate_existing_case,
    render_case,
    render_markdown_report,
)


def _args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--suite",
        default="core",
        help="Suite ID (currently 'core') or a suite directory/JSON path",
    )
    parser.add_argument(
        "--benchmark-dir",
        default=None,
        help="Benchmark directory (default: benchmarks/educational/v1)",
    )
    parser.add_argument(
        "--case",
        action="append",
        default=None,
        help="Run only this case ID (repeatable)",
    )
    parser.add_argument(
        "--mode",
        choices=["render", "evaluate", "cached", "all"],
        default="render",
        help=(
            "render = authored offline media renders; evaluate = inspect supplied "
            "artifacts; cached = evaluate cases with default_workflow; all = render "
            "available media cases and cached cases"
        ),
    )
    parser.add_argument("--workflow-dir", default=None)
    parser.add_argument("--job-dir", default=None)
    parser.add_argument("--output-dir", default=str(ROOT / "artifacts" / "benchmarks"))
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--json", action="store_true", help="Print JSON summary")
    parser.add_argument("--report", default=None, help="Markdown report path")
    parser.add_argument("--no-video", action="store_true", help="Skip MP4 inspection")
    parser.add_argument(
        "--fail-on",
        choices=["critical", "failure", "none"],
        default="critical",
        help="Exit non-zero on critical failures, any failure, or never",
    )
    parser.add_argument("--list", action="store_true", help="List benchmark cases")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _args(argv)
    if args.benchmark_dir:
        suite_source = Path(args.benchmark_dir).expanduser()
    elif Path(args.suite).exists():
        suite_source = Path(args.suite).expanduser()
    elif args.suite == "core":
        suite_source = default_benchmark_dir()
    else:
        suite_source = default_benchmark_dir()
    try:
        suite = load_benchmark_suite(suite_source)
    except BenchmarkError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.list:
        for case in suite.cases:
            marker = "renderable" if case.media else "evaluate-only"
            workflow = f" workflow={case.default_workflow}" if case.default_workflow else ""
            print(
                f"{case.case_id:36} {case.subject:20} {case.difficulty:12} "
                f"{marker}{workflow}"
            )
        return 0
    try:
        selected = suite.selected(args.case)
    except BenchmarkError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.mode == "evaluate" and (not args.workflow_dir and not args.job_dir):
        print(
            "error: evaluate mode requires --workflow-dir and/or --job-dir",
            file=sys.stderr,
        )
        return 2
    if args.mode == "evaluate" and len(selected) != 1:
        print(
            "error: evaluate mode accepts exactly one --case with supplied artifacts",
            file=sys.stderr,
        )
        return 2
    run_id = args.run_id or benchmark_run_id()
    output_root = Path(args.output_dir).expanduser().resolve()
    run_root = output_root / run_id
    run_root.mkdir(parents=True, exist_ok=True)
    runs = []
    skipped: list[dict[str, str]] = []
    if args.mode in {"render", "all"}:
        for case in selected:
            if not case.media:
                skipped.append(
                    {
                        "case_id": case.case_id,
                        "reason": "no authored media specification",
                    }
                )
                continue
            print(f"[render] {case.case_id}", file=sys.stderr)
            runs.append(
                render_case(
                    case,
                    output_root=output_root,
                    run_id=run_id,
                    evaluation_video=not args.no_video,
                )
            )
    if args.mode in {"cached", "all"}:
        for case in selected:
            if not case.default_workflow:
                continue
            workflow = (ROOT / case.default_workflow).resolve()
            print(f"[cached] {case.case_id}", file=sys.stderr)
            runs.append(
                evaluate_existing_case(
                    case,
                    run_id=run_id,
                    workflow_dir=workflow,
                    mode="cached_artifacts",
                    evaluation_dir=run_root / case.case_id,
                    evaluation_video=not args.no_video,
                )
            )
    if args.mode == "evaluate":
        case = selected[0]
        evaluation_dir = run_root / case.case_id
        runs.append(
            evaluate_existing_case(
                case,
                run_id=run_id,
                workflow_dir=args.workflow_dir,
                job_dir=args.job_dir,
                mode="supplied_artifacts",
                evaluation_dir=evaluation_dir,
                evaluation_video=not args.no_video,
            )
        )
    if not runs:
        print("error: no benchmark cases were executed", file=sys.stderr)
        return 2
    summary = build_summary(suite, runs, run_id=run_id, mode=args.mode)
    summary["skipped_cases"] = skipped
    summary_path = run_root / "benchmark_summary.json"
    summary_path.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    report_path = Path(args.report).expanduser() if args.report else run_root / "report.md"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(render_markdown_report(summary), encoding="utf-8")
    if args.json:
        print(json.dumps(summary, indent=2, ensure_ascii=False))
    else:
        print(
            f"Educational benchmark {run_id}: {len(runs)} case(s), "
            f"{summary['totals']['critical_failures']} critical failure(s), "
            f"{summary['totals']['failed_checks']} failed check(s), "
            f"{summary['totals']['warnings']} warning(s)"
        )
        print(f"Summary: {summary_path}")
        print(f"Report:  {report_path}")
        for run in runs:
            print(
                f"- {run.case.case_id}: {run.evaluation.overall} "
                f"({len(run.evaluation.failed_checks)} failed, "
                f"{len(run.evaluation.warnings)} warnings)"
            )
    totals = summary["totals"]
    if args.fail_on == "critical" and totals["critical_failures"]:
        return 1
    if args.fail_on == "failure" and totals["failed_checks"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
