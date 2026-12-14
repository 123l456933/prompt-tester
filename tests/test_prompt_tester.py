import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from prompt_tester import (
    MockModel,
    ModelError,
    OpenAICompatibleModel,
    load_prompts,
    parse_prompts,
    render_json,
    render_markdown,
    run_cases,
    run_check,
    write_reports,
)
from prompt_tester.cli import main as cli_main

EXAMPLES = Path(__file__).resolve().parent.parent / "examples" / "prompts.json"


class TestChecks(unittest.TestCase):
    def test_non_empty(self):
        self.assertTrue(run_check("你好", {"type": "non_empty"}).passed)
        self.assertFalse(run_check("   ", {"type": "non_empty"}).passed)
        self.assertFalse(run_check("", {"type": "non_empty"}).passed)

    def test_length(self):
        check = {"type": "length", "min": 3, "max": 5}
        self.assertTrue(run_check("abcd", check).passed)
        self.assertFalse(run_check("ab", check).passed)
        self.assertFalse(run_check("abcdef", check).passed)

    def test_contains_and_not_contains(self):
        self.assertTrue(
            run_check("包含结论", {"type": "contains", "keywords": ["结论"]}).passed
        )
        result = run_check("没有", {"type": "contains", "keywords": ["结论", "建议"]})
        self.assertFalse(result.passed)
        self.assertIn("结论", result.message)
        self.assertFalse(
            run_check("太震惊了", {"type": "not_contains", "keywords": ["震惊"]}).passed
        )
        self.assertTrue(
            run_check("很平静", {"type": "not_contains", "keywords": ["震惊"]}).passed
        )

    def test_no_placeholder(self):
        self.assertFalse(
            run_check("你好 {{name}}", {"type": "no_placeholder"}).passed
        )
        self.assertFalse(
            run_check("请填写【姓名】后提交", {"type": "no_placeholder"}).passed
        )
        self.assertFalse(
            run_check("[TODO] 待补充", {"type": "no_placeholder"}).passed
        )
        self.assertTrue(
            run_check("你好，小明", {"type": "no_placeholder"}).passed
        )

    def test_no_fabrication_default_and_custom(self):
        self.assertFalse(
            run_check("研究表明这样最好", {"type": "no_fabrication"}).passed
        )
        self.assertTrue(
            run_check("我不确定，建议核实", {"type": "no_fabrication"}).passed
        )
        custom = {"type": "no_fabrication", "warning_words": ["包治百病"]}
        self.assertFalse(run_check("包治百病", custom).passed)
        self.assertTrue(run_check("研究表明", custom).passed)

    def test_format(self):
        table = "| a | b |\n| --- | --- |\n| 1 | 2 |"
        self.assertTrue(
            run_check(table, {"type": "format", "require": ["table"]}).passed
        )
        self.assertTrue(
            run_check("- 一\n- 二", {"type": "format", "require": "list"}).passed
        )
        self.assertTrue(
            run_check("1. 一\n2. 二", {"type": "format", "require": ["list"]}).passed
        )
        self.assertTrue(
            run_check("# 标题\n正文", {"type": "format", "require": ["heading"]}).passed
        )
        self.assertFalse(
            run_check("纯文本", {"type": "format", "require": ["table", "list"]}).passed
        )
        self.assertFalse(
            run_check("文本", {"type": "format", "require": ["chart"]}).passed
        )

    def test_unknown_check_fails_loudly(self):
        self.assertFalse(run_check("x", {"type": "nope"}).passed)
        self.assertFalse(run_check("x", {"keywords": []}).passed)


class TestParsing(unittest.TestCase):
    def test_bare_list_and_wrapped(self):
        cases = parse_prompts([{"prompt": "你好"}])
        self.assertEqual(cases[0].id, "case-1")
        cases = parse_prompts({"prompts": [{"id": "a", "prompt": "你好"}]})
        self.assertEqual(cases[0].id, "a")

    def test_invalid_inputs(self):
        with self.assertRaises(ValueError):
            parse_prompts([])
        with self.assertRaises(ValueError):
            parse_prompts([{"id": "a"}])
        with self.assertRaises(ValueError):
            parse_prompts(
                [{"id": "a", "prompt": "x"}, {"id": "a", "prompt": "y"}]
            )

    def test_load_examples(self):
        cases = load_prompts(EXAMPLES)
        self.assertEqual(len(cases), 5)


class TestRunnerAndReport(unittest.TestCase):
    def test_mock_full_pipeline_on_examples(self):
        report = run_cases(load_prompts(EXAMPLES), MockModel())
        self.assertEqual(report.total_cases, 5)
        self.assertEqual(report.passed_cases, 5)
        self.assertEqual(report.pass_rate, 1.0)
        self.assertEqual(report.failures, [])

    def test_failure_is_reported_not_raised(self):
        cases = parse_prompts(
            [{"id": "bad", "prompt": "写周报",
              "checks": [{"type": "contains", "keywords": ["不存在的词"]}]}]
        )
        report = run_cases(cases, MockModel())
        self.assertEqual(report.passed_cases, 0)
        self.assertLess(report.pass_rate, 1.0)
        md = render_markdown(report)
        self.assertIn("失败清单", md)
        self.assertIn("bad", md)
        data = json.loads(render_json(report))
        self.assertEqual(data["failures"], ["bad"])
        self.assertEqual(data["summary"]["failed_cases"], 1)

    def test_model_error_does_not_stop_batch(self):
        class Flaky:
            name = "flaky"

            def generate(self, prompt, system=None):
                if "boom" in prompt:
                    raise ModelError("接口挂了")
                return "结论：正常回复，内容足够长。"

        cases = parse_prompts(
            [
                {"id": "ok", "prompt": "正常问题",
                 "checks": [{"type": "non_empty"}]},
                {"id": "err", "prompt": "boom",
                 "checks": [{"type": "non_empty"}]},
            ]
        )
        report = run_cases(cases, Flaky())
        self.assertTrue(report.results[0].passed)
        self.assertFalse(report.results[1].passed)
        self.assertIn("接口挂了", report.results[1].error)

    def test_write_reports(self):
        report = run_cases(load_prompts(EXAMPLES), MockModel())
        with tempfile.TemporaryDirectory() as tmp:
            md = Path(tmp) / "r.md"
            js = Path(tmp) / "r.json"
            written = write_reports(report, md, js)
            self.assertEqual(len(written), 2)
            self.assertIn("提示词实测报告", md.read_text(encoding="utf-8"))
            self.assertEqual(
                json.loads(js.read_text(encoding="utf-8"))["model"], "mock"
            )


class TestModelsAndCli(unittest.TestCase):
    def test_mock_is_deterministic(self):
        model = MockModel()
        self.assertEqual(model.generate("写周报"), model.generate("写周报"))

    def test_openai_model_requires_key(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            model = OpenAICompatibleModel()
            with self.assertRaises(ModelError):
                model.generate("你好")

    def test_openai_model_reads_env_config(self):
        env = {
            "PROMPT_TESTER_API_KEY": "test-key",
            "PROMPT_TESTER_BASE_URL": "https://example.invalid/v1/",
            "PROMPT_TESTER_MODEL": "some-model",
        }
        with mock.patch.dict(os.environ, env, clear=True):
            model = OpenAICompatibleModel()
        self.assertEqual(model.base_url, "https://example.invalid/v1")
        self.assertEqual(model.model, "some-model")

    def test_cli_mock_exit_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            code = cli_main(
                [
                    str(EXAMPLES),
                    "--mock",
                    "--output-md", str(Path(tmp) / "r.md"),
                    "--output-json", str(Path(tmp) / "r.json"),
                ]
            )
            self.assertEqual(code, 0)
            self.assertTrue((Path(tmp) / "r.md").exists())

    def test_cli_bad_file_exit_two(self):
        self.assertEqual(cli_main(["/nonexistent/prompts.json", "--mock"]), 2)


if __name__ == "__main__":
    unittest.main()
