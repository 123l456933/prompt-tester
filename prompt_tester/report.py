"""Render a RunReport as Markdown (for humans) and JSON (for machines)."""

from __future__ import annotations

import json
from pathlib import Path

from .runner import RunReport


def render_markdown(report: RunReport, summary_chars: int = 200) -> str:
    lines = [
        "# 提示词实测报告",
        "",
        f"- 模型：`{report.model_name}`",
        f"- 提示词：{report.passed_cases}/{report.total_cases} 条全部通过",
        f"- 检查项：{report.passed_checks}/{report.total_checks} 项通过"
        f"（通过率 {report.pass_rate:.1%}）",
        "",
    ]
    if report.failures:
        lines += ["## 失败清单", ""]
        for r in report.failures:
            if r.error:
                lines.append(f"- `{r.id}`：调用失败 — {r.error}")
            else:
                failed = [c for c in r.checks if not c.passed]
                detail = "；".join(f"{c.type}（{c.message}）" for c in failed)
                lines.append(f"- `{r.id}`：{detail}")
        lines.append("")
    else:
        lines += ["## 失败清单", "", "无，全部通过 ✅", ""]

    lines += ["## 明细", ""]
    for r in report.results:
        status = "✅ 通过" if r.passed else "❌ 失败"
        lines += [
            f"### `{r.id}` — {status}",
            "",
            f"**提示词**：{r.prompt}",
            "",
        ]
        if r.error:
            lines += [f"**错误**：{r.error}", ""]
        else:
            summary = r.output.strip()[:summary_chars].replace("\n", " ")
            lines += [
                f"**输出摘要**：{summary}",
                "",
                "| 检查 | 结果 | 说明 |",
                "| --- | --- | --- |",
            ]
            for c in r.checks:
                lines.append(
                    f"| {c.type} | {'✅' if c.passed else '❌'} | {c.message} |"
                )
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def render_json(report: RunReport) -> str:
    return json.dumps(report.to_dict(), ensure_ascii=False, indent=2) + "\n"


def write_reports(
    report: RunReport,
    markdown_path: str | Path | None = "prompt-tester-report.md",
    json_path: str | Path | None = "prompt-tester-report.json",
) -> list[Path]:
    written: list[Path] = []
    if markdown_path:
        path = Path(markdown_path)
        path.write_text(render_markdown(report), encoding="utf-8")
        written.append(path)
    if json_path:
        path = Path(json_path)
        path.write_text(render_json(report), encoding="utf-8")
        written.append(path)
    return written
