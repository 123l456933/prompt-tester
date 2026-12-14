"""Load a prompt list, run it against a model, and check every output."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path

from .checks import CheckResult, run_checks
from .models import ModelError


@dataclass
class PromptCase:
    id: str
    prompt: str
    system: str | None = None
    checks: list[dict] = field(default_factory=list)


@dataclass
class CaseResult:
    id: str
    prompt: str
    output: str
    checks: list[CheckResult]
    error: str | None = None
    latency_ms: float = 0.0

    @property
    def passed(self) -> bool:
        return self.error is None and all(c.passed for c in self.checks)

    def to_dict(self, summary_chars: int = 200) -> dict:
        return {
            "id": self.id,
            "prompt": self.prompt,
            "passed": self.passed,
            "error": self.error,
            "latency_ms": round(self.latency_ms, 1),
            "output": self.output,
            "output_summary": self.output.strip()[:summary_chars],
            "checks": [c.to_dict() for c in self.checks],
        }


@dataclass
class RunReport:
    model_name: str
    results: list[CaseResult]

    @property
    def total_cases(self) -> int:
        return len(self.results)

    @property
    def passed_cases(self) -> int:
        return sum(1 for r in self.results if r.passed)

    @property
    def total_checks(self) -> int:
        return sum(len(r.checks) for r in self.results)

    @property
    def passed_checks(self) -> int:
        return sum(1 for r in self.results for c in r.checks if c.passed)

    @property
    def pass_rate(self) -> float:
        """Fraction of individual checks that passed (0.0-1.0)."""
        if self.total_checks == 0:
            return 1.0 if self.passed_cases == self.total_cases else 0.0
        return self.passed_checks / self.total_checks

    @property
    def failures(self) -> list[CaseResult]:
        return [r for r in self.results if not r.passed]

    def to_dict(self) -> dict:
        return {
            "model": self.model_name,
            "summary": {
                "total_cases": self.total_cases,
                "passed_cases": self.passed_cases,
                "failed_cases": self.total_cases - self.passed_cases,
                "total_checks": self.total_checks,
                "passed_checks": self.passed_checks,
                "pass_rate": round(self.pass_rate, 4),
            },
            "failures": [r.id for r in self.failures],
            "results": [r.to_dict() for r in self.results],
        }


def parse_prompts(data) -> list[PromptCase]:
    """Accept either a bare list or ``{"prompts": [...]}``."""
    if isinstance(data, dict):
        data = data.get("prompts")
    if not isinstance(data, list) or not data:
        raise ValueError("提示词文件应为非空 JSON 数组，或包含 prompts 数组的对象")
    cases: list[PromptCase] = []
    seen: set[str] = set()
    for i, item in enumerate(data):
        if not isinstance(item, dict) or not item.get("prompt"):
            raise ValueError(f"第 {i + 1} 条提示词缺少 prompt 字段: {item!r}")
        case_id = str(item.get("id") or f"case-{i + 1}")
        if case_id in seen:
            raise ValueError(f"提示词 id 重复: {case_id}")
        seen.add(case_id)
        checks = item.get("checks") or []
        if not isinstance(checks, list):
            raise ValueError(f"提示词 {case_id} 的 checks 应为数组")
        cases.append(
            PromptCase(
                id=case_id,
                prompt=str(item["prompt"]),
                system=item.get("system"),
                checks=checks,
            )
        )
    return cases


def load_prompts(path: str | Path) -> list[PromptCase]:
    text = Path(path).read_text(encoding="utf-8")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"提示词文件不是合法 JSON: {exc}") from exc
    return parse_prompts(data)


def run_cases(cases: list[PromptCase], model) -> RunReport:
    """Run every case. One case failing (even with a model error) never
    stops the rest of the batch — failures are data, not crashes."""
    results: list[CaseResult] = []
    for case in cases:
        start = time.perf_counter()
        output, error = "", None
        try:
            output = model.generate(case.prompt, system=case.system) or ""
        except ModelError as exc:
            error = str(exc)
        except Exception as exc:  # a custom backend may raise anything
            error = f"{type(exc).__name__}: {exc}"
        latency = (time.perf_counter() - start) * 1000
        checks = run_checks(output, case.checks) if error is None else []
        results.append(
            CaseResult(
                id=case.id,
                prompt=case.prompt,
                output=output,
                checks=checks,
                error=error,
                latency_ms=latency,
            )
        )
    return RunReport(
        model_name=getattr(model, "name", type(model).__name__), results=results
    )
