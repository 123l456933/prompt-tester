"""Quality checks applied to model outputs.

Each check is a dict like ``{"type": "contains", "keywords": ["结论"]}``.
A check returns a :class:`CheckResult` with a human-readable message so the
report can explain *why* something failed instead of just saying "fail".
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass

# Words that often signal a model is inventing facts. Users can override the
# list per check via ``warning_words``; these defaults are only a starting
# point, not a verdict.
DEFAULT_WARNING_WORDS = [
    "据内部消息",
    "百分之百保证",
    "绝对有效",
    "官方已确认",
    "研究表明",
    "众所周知",
]

_PLACEHOLDER_PATTERNS = [
    (re.compile(r"\{\{.*?\}\}", re.DOTALL), "{{ }}"),
    (re.compile(r"【[^】]*】"), "【】"),
    (re.compile(r"\[\s*(?:TODO|TBD|待填|占位)[^\]]*\]", re.IGNORECASE), "[TODO]"),
    (re.compile(r"<\s*(?:your|insert|填写)[^>]*>", re.IGNORECASE), "<insert ...>"),
]


@dataclass
class CheckResult:
    type: str
    passed: bool
    message: str

    def to_dict(self) -> dict:
        return asdict(self)


def _keywords(check: dict) -> list[str]:
    words = check.get("keywords", check.get("value", []))
    if isinstance(words, str):
        return [words]
    return [str(w) for w in words]


def check_non_empty(output: str, check: dict) -> CheckResult:
    ok = bool(output.strip())
    return CheckResult("non_empty", ok, "输出非空" if ok else "输出为空或只有空白")


def check_length(output: str, check: dict) -> CheckResult:
    n = len(output.strip())
    lo = check.get("min")
    hi = check.get("max")
    if lo is not None and n < int(lo):
        return CheckResult("length", False, f"长度 {n} 小于最小值 {lo}")
    if hi is not None and n > int(hi):
        return CheckResult("length", False, f"长度 {n} 大于最大值 {hi}")
    return CheckResult("length", True, f"长度 {n} 在区间 [{lo}, {hi}] 内")


def check_contains(output: str, check: dict) -> CheckResult:
    words = _keywords(check)
    missing = [w for w in words if w not in output]
    if missing:
        return CheckResult("contains", False, f"缺少关键词: {', '.join(missing)}")
    return CheckResult("contains", True, f"包含全部关键词: {', '.join(words)}")


def check_not_contains(output: str, check: dict) -> CheckResult:
    words = _keywords(check)
    found = [w for w in words if w in output]
    if found:
        return CheckResult("not_contains", False, f"出现禁用词: {', '.join(found)}")
    return CheckResult("not_contains", True, "未出现禁用词")


def check_no_placeholder(output: str, check: dict) -> CheckResult:
    hits = []
    for pattern, label in _PLACEHOLDER_PATTERNS:
        for match in pattern.findall(output):
            hits.append(f"{label}: {match if isinstance(match, str) else match[0]}")
    if hits:
        return CheckResult(
            "no_placeholder", False, "疑似占位符未替换: " + "; ".join(hits[:5])
        )
    return CheckResult("no_placeholder", True, "未发现未替换的占位符")


def check_no_fabrication(output: str, check: dict) -> CheckResult:
    words = check.get("warning_words") or DEFAULT_WARNING_WORDS
    if isinstance(words, str):
        words = [words]
    found = [str(w) for w in words if str(w) in output]
    if found:
        return CheckResult(
            "no_fabrication",
            False,
            "出现疑似编造警示词（请人工核实）: " + ", ".join(found),
        )
    return CheckResult("no_fabrication", True, "未出现编造警示词")


def _has_table(output: str) -> bool:
    lines = [ln.strip() for ln in output.splitlines()]
    return any(ln.startswith("|") and ln.endswith("|") for ln in lines) and any(
        re.match(r"^\|[\s:\-|]+\|$", ln) for ln in lines
    )


def _has_list(output: str) -> bool:
    return bool(re.search(r"^\s*(?:[-*+]|\d+[.)、])\s+\S", output, re.MULTILINE))


def _has_heading(output: str) -> bool:
    return bool(re.search(r"^#{1,6}\s+\S", output, re.MULTILINE))


_FORMAT_DETECTORS = {"table": _has_table, "list": _has_list, "heading": _has_heading}
_FORMAT_LABELS = {"table": "表格", "list": "列表", "heading": "标题"}


def check_format(output: str, check: dict) -> CheckResult:
    required = check.get("require", check.get("requires", []))
    if isinstance(required, str):
        required = [required]
    missing, unknown = [], []
    for name in required:
        detector = _FORMAT_DETECTORS.get(str(name))
        if detector is None:
            unknown.append(str(name))
        elif not detector(output):
            missing.append(_FORMAT_LABELS[str(name)])
    if unknown:
        return CheckResult(
            "format", False,
            f"未知格式要求: {', '.join(unknown)}（支持 table/list/heading）",
        )
    if missing:
        return CheckResult("format", False, "缺少格式元素: " + ", ".join(missing))
    labels = ", ".join(_FORMAT_LABELS[str(n)] for n in required)
    return CheckResult("format", True, f"包含所需格式: {labels}")


_CHECKERS = {
    "non_empty": check_non_empty,
    "length": check_length,
    "contains": check_contains,
    "not_contains": check_not_contains,
    "no_placeholder": check_no_placeholder,
    "no_fabrication": check_no_fabrication,
    "format": check_format,
}

SUPPORTED_CHECKS = tuple(_CHECKERS)


def run_check(output: str, check: dict) -> CheckResult:
    """Run one check dict against ``output``. Unknown types fail loudly."""
    if not isinstance(check, dict) or "type" not in check:
        return CheckResult("unknown", False, f"检查规则格式错误（需要 type 字段）: {check!r}")
    checker = _CHECKERS.get(str(check["type"]))
    if checker is None:
        return CheckResult(
            str(check["type"]),
            False,
            f"不支持的检查类型: {check['type']}（支持: {', '.join(SUPPORTED_CHECKS)}）",
        )
    return checker(output or "", check)


def run_checks(output: str, checks: list[dict] | None) -> list[CheckResult]:
    return [run_check(output, c) for c in (checks or [])]
