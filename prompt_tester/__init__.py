"""prompt-tester: batch-test prompts against an LLM with quality checks."""

from .checks import SUPPORTED_CHECKS, run_check, run_checks
from .models import MockModel, ModelError, OpenAICompatibleModel
from .report import render_json, render_markdown, write_reports
from .runner import PromptCase, RunReport, load_prompts, parse_prompts, run_cases

__version__ = "0.1.0"

__all__ = [
    "SUPPORTED_CHECKS",
    "MockModel",
    "ModelError",
    "OpenAICompatibleModel",
    "PromptCase",
    "RunReport",
    "load_prompts",
    "parse_prompts",
    "render_json",
    "render_markdown",
    "run_cases",
    "run_check",
    "run_checks",
    "write_reports",
    "__version__",
]
