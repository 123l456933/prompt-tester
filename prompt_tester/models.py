"""Pluggable model backends.

- :class:`MockModel` — deterministic, offline, zero cost. Use it to try the
  tool, demo the report, and run the test suite.
- :class:`OpenAICompatibleModel` — talks to any OpenAI-compatible
  ``/chat/completions`` endpoint using only ``urllib``. The API key comes
  from the ``PROMPT_TESTER_API_KEY`` environment variable; it is never read
  from a config file or command-line flag, so it cannot end up in shell
  history or a committed file by accident.

Any object with a ``generate(prompt, system=None) -> str`` method (and a
``name`` attribute) can be plugged into the runner.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request


class ModelError(RuntimeError):
    """Raised when a model call fails (network, auth, bad response...)."""


class MockModel:
    """A deterministic fake model for offline demos and tests.

    It returns a structured, plausible-looking answer. It is *not* trying
    to be smart — its job is to exercise the checking and reporting
    pipeline without spending a single token.
    """

    name = "mock"

    def generate(self, prompt: str, system: str | None = None) -> str:
        if "周报" in prompt:
            return (
                "# 本周周报\n\n"
                "## 本周完成\n"
                "- 完成核心功能开发并通过自测\n"
                "- 修复了上周遗留的两个问题\n\n"
                "## 下周计划\n"
                "- 推进联调与文档补齐\n\n"
                "| 事项 | 状态 |\n"
                "| --- | --- |\n"
                "| 核心功能 | 已完成 |\n"
                "| 联调 | 进行中 |\n"
            )
        if "标题" in prompt:
            return (
                "# 标题候选\n\n"
                "1. 三个方法，帮你把效率翻倍\n"
                "2. 新手也能上手的实用指南\n"
                "3. 别再踩坑了：常见问题一次说清\n"
            )
        if "总结" in prompt or "摘要" in prompt:
            return (
                "# 摘要\n\n"
                "- 核心观点：先明确目标，再拆解步骤\n"
                "- 关键结论：小步验证比一次做完更可靠\n"
            )
        return (
            "# 回复\n\n"
            "结论：这是一个离线演示用的模拟回复，用于验证检查与报告流程。\n\n"
            "- 要点一：结构清晰\n"
            "- 要点二：内容完整\n"
        )


class OpenAICompatibleModel:
    """Call an OpenAI-compatible chat-completions endpoint via urllib."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        timeout: float = 60.0,
    ) -> None:
        self.api_key = api_key or os.environ.get("PROMPT_TESTER_API_KEY", "")
        self.base_url = (
            base_url
            or os.environ.get("PROMPT_TESTER_BASE_URL", "https://api.openai.com/v1")
        ).rstrip("/")
        self.model = model or os.environ.get("PROMPT_TESTER_MODEL", "gpt-4o-mini")
        self.timeout = timeout
        self.name = self.model

    def generate(self, prompt: str, system: str | None = None) -> str:
        if not self.api_key:
            raise ModelError(
                "未设置环境变量 PROMPT_TESTER_API_KEY。"
                "请先 export PROMPT_TESTER_API_KEY=你的Key，或用 --mock 离线演示。"
            )
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        payload = json.dumps(
            {"model": self.model, "messages": messages}
        ).encode("utf-8")
        request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", "replace")[:300]
            raise ModelError(f"模型接口返回 HTTP {exc.code}: {body}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ModelError(f"模型接口请求失败: {exc}") from exc
        try:
            return data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as exc:
            raise ModelError(f"模型接口返回格式异常: {str(data)[:300]}") from exc
