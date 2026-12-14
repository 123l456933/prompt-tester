"""Command-line interface.

    python -m prompt_tester prompts.json --mock        # offline demo
    python -m prompt_tester prompts.json               # real model call

Exit code is 0 when every check passes, 1 when something fails (handy in
CI), and 2 for usage / input errors.
"""

from __future__ import annotations

import argparse
import sys

from .models import MockModel, OpenAICompatibleModel
from .report import write_reports
from .runner import load_prompts, run_cases


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="prompt-tester",
        description="一批提示词逐条调用大模型，按质量规则自动检查，生成实测报告。",
    )
    parser.add_argument("prompts", help="提示词清单 JSON 文件路径")
    parser.add_argument(
        "--mock", action="store_true",
        help="使用内置 mock 模型离线演示（不花钱、不联网）",
    )
    parser.add_argument("--model", help="模型名（默认读环境变量 PROMPT_TESTER_MODEL）")
    parser.add_argument(
        "--base-url",
        help="OpenAI 兼容接口地址（默认读环境变量 PROMPT_TESTER_BASE_URL）",
    )
    parser.add_argument(
        "--output-md", default="prompt-tester-report.md", help="Markdown 报告路径"
    )
    parser.add_argument(
        "--output-json", default="prompt-tester-report.json", help="JSON 报告路径"
    )
    parser.add_argument(
        "--no-report", action="store_true", help="只在终端打印结果，不写报告文件"
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        cases = load_prompts(args.prompts)
    except (OSError, ValueError) as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2

    model = (
        MockModel()
        if args.mock
        else OpenAICompatibleModel(base_url=args.base_url, model=args.model)
    )
    report = run_cases(cases, model)

    for r in report.results:
        mark = "✅" if r.passed else "❌"
        extra = f" — {r.error}" if r.error else ""
        print(f"{mark} {r.id}{extra}")
    print(
        f"\n通过率 {report.pass_rate:.1%}"
        f"（检查项 {report.passed_checks}/{report.total_checks}，"
        f"提示词 {report.passed_cases}/{report.total_cases}）"
    )
    if not args.no_report:
        for path in write_reports(report, args.output_md, args.output_json):
            print(f"报告已写入 {path}")
    return 0 if not report.failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
