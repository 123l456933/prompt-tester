# prompt-tester（提示词批量实测工具）

> Batch-test your prompts against an LLM, check every output with automatic quality rules, and get a Markdown + JSON report — pure standard library, zero dependencies.

## 这是什么？适合谁？

你手里攒了一批提示词（写周报的、改标题的、做总结的……），想知道它们到底好不好用。以前的做法是：一条条粘贴到聊天窗口，看回复，凭感觉判断。提示词一多、模型一换，就全乱套了。

prompt-tester 把这件事变成一键批量实测：

1. 你把提示词写进一个 JSON 清单，每条附带几条「质量要求」（比如必须包含某个词、不能太长、必须有表格、不能留着没替换的占位符）；
2. 工具逐条调用大模型；
3. 每条回复自动按要求检查，给出通过/失败和具体原因；
4. 最后生成一份 Markdown 报告（给人看）和一份 JSON 报告（给程序/CI 用），带总通过率和失败清单。

适合谁：

- **提示词作者/卖家**：交付前把整包提示词实测一遍，别把坏的卖给买家；
- **内容运营**：周报、标题、摘要等固定提示词，换模型或改版后快速回归；
- **开发者**：把提示词当代码管，改完跑一遍「测试」，通过率掉了立刻知道；
- **任何人**：先用内置 mock 模型离线跑通流程，不花一分钱，再接真实模型。

## 典型使用场景

**场景一：交付前验收一包提示词。** 你写了 30 条提示词准备交付/上架。把它们放进清单，每条加上非空、长度、关键词、占位符检查，跑一遍真实模型，失败清单就是你的返工清单。

**场景二：换模型对比。** 同一份清单，分别用两个模型（改环境变量里的模型名）各跑一遍，对比两份报告的通过率，用数据决定用哪个，而不是凭感觉。

**场景三：改版回归。** 你优化了几条提示词的措辞。重新跑同一份清单，确认原来通过的没有被改坏——就像代码改完要跑单元测试一样。

## 快速开始

不需要安装任何依赖，Python 3.10+ 即可。克隆后在项目目录里直接运行：

```bash
# 1. 离线演示（内置 mock 模型，不联网、不花钱）
python -m prompt_tester examples/prompts.json --mock

# 2. 真实调用（Key 只走环境变量，不要写进任何文件）
export PROMPT_TESTER_API_KEY="你的 API Key"
export PROMPT_TESTER_MODEL="gpt-4o-mini"          # 可选，默认 gpt-4o-mini
export PROMPT_TESTER_BASE_URL="https://api.openai.com/v1"  # 可选，任何 OpenAI 兼容接口
python -m prompt_tester examples/prompts.json
```

运行后终端会逐条打印 ✅/❌ 和总通过率，并生成两个报告文件：

- `prompt-tester-report.md` — 人读的报告：通过率、失败清单、每条的输出摘要和逐项检查结果；
- `prompt-tester-report.json` — 机读的报告：结构化数据，可接 CI 或自己的脚本。

退出码：全部通过为 `0`，有失败为 `1`（可直接卡 CI），输入错误为 `2`。

可选参数：`--model` / `--base-url` 覆盖环境变量，`--output-md` / `--output-json` 改报告路径，`--no-report` 只看终端结果不写文件。

也可以安装后用命令名运行：

```bash
pip install .
prompt-tester examples/prompts.json --mock
```

## 提示词清单格式

JSON 文件，顶层可以是数组，也可以是 `{"prompts": [...]}`。每条包含：

| 字段 | 必填 | 说明 |
| --- | --- | --- |
| `id` | 否 | 唯一标识，报告里靠它定位；不写会自动编号 |
| `prompt` | 是 | 提示词正文 |
| `system` | 否 | 系统提示词 |
| `checks` | 否 | 检查规则列表，见下表 |

```json
{
  "prompts": [
    {
      "id": "weekly-report",
      "prompt": "帮我写一份本周周报，要求有标题、列表和表格。",
      "system": "你是一位简洁专业的职场写作助手。",
      "checks": [
        {"type": "non_empty"},
        {"type": "length", "min": 50, "max": 2000},
        {"type": "contains", "keywords": ["周报"]},
        {"type": "format", "require": ["heading", "list", "table"]},
        {"type": "no_placeholder"},
        {"type": "no_fabrication"}
      ]
    }
  ]
}
```

完整示例见 [`examples/prompts.json`](examples/prompts.json)（写周报、起标题、做总结、礼貌回复、大白话解释，共 5 条虚构的通用提示词）。

## 功能说明：检查规则

| 规则 `type` | 参数 | 检查什么 |
| --- | --- | --- |
| `non_empty` | — | 输出非空（模型偶尔会返回空回复） |
| `length` | `min` / `max` | 输出长度（字符数）是否在区间内，防太短敷衍、太长注水 |
| `contains` | `keywords` | 必须包含的关键词（全部都要有），如结论、指定术语 |
| `not_contains` | `keywords` | 禁用词，如夸张词、不当用语 |
| `no_placeholder` | — | 是否留着没替换的占位符：`{{ }}`、`【】`、`[TODO]` 等 |
| `no_fabrication` | `warning_words`（可选） | 是否出现疑似编造的警示词（如「研究表明」「百分之百保证」）；命中不代表一定编造，报告会提示人工核实 |
| `format` | `require`: `table` / `list` / `heading` | 格式要求：必须含 Markdown 表格、列表或标题 |

每条检查失败时都会给出具体原因（缺了哪个词、长度是多少、哪个占位符没替换），而不是只有一个红叉。

### 模型调用层（可插拔）

- **mock 模型**（`--mock`）：离线、确定性、零成本。回复是结构化的模拟文本，专门用来跑通「调用 → 检查 → 报告」全流程和做演示。注意：mock 通过只说明流程没问题，不代表真实模型回复的质量。
- **OpenAI 兼容模型**（默认）：用标准库 `urllib` 调用任何 OpenAI 兼容的 `/chat/completions` 接口。配置全部走环境变量：`PROMPT_TESTER_API_KEY`（必填）、`PROMPT_TESTER_BASE_URL`、`PROMPT_TESTER_MODEL`。
- **自定义模型**：在代码里传入任何带 `generate(prompt, system=None) -> str` 方法和 `name` 属性的对象即可：

```python
from prompt_tester import load_prompts, run_cases, render_markdown

class MyModel:
    name = "my-model"
    def generate(self, prompt, system=None):
        return "结论：……"

report = run_cases(load_prompts("examples/prompts.json"), MyModel())
print(report.pass_rate)
print(render_markdown(report))
```

单条调用失败（网络错误、接口报错）不会中断整批：失败会记录在报告里，其余提示词继续跑。

## FAQ

**Q1：mock 模式跑通了，能说明我的提示词好用吗？**
不能。mock 是假模型，回复是预置的模拟文本，它只验证工具流程（清单解析、检查规则、报告生成）没问题。判断提示词质量必须接真实模型跑。

**Q2：API Key 放在哪里安全？**
只放环境变量 `PROMPT_TESTER_API_KEY`。本工具故意不支持把 Key 写进配置文件或命令行参数——前者容易误提交到 Git，后者会留在 shell 历史里。报告文件里也不会出现 Key。

**Q3：`no_fabrication` 说我「疑似编造」，是不是模型真的在编？**
不一定。它查的是警示词（如无出处的「研究表明」「官方已确认」），命中只是提醒你人工核实这句话的出处。你可以在规则里用 `warning_words` 换成自己领域的警示词列表。

**Q4：能接非 OpenAI 的模型吗？**
只要接口兼容 OpenAI 的 `/chat/completions` 格式，把 `PROMPT_TESTER_BASE_URL` 和 `PROMPT_TESTER_MODEL` 改成对应服务的值即可。不兼容的服务可以按上面「自定义模型」的方式写一个小适配类。

**Q5：检查规则能自己加吗？**
可以在 `prompt_tester/checks.py` 里加一个函数并注册到 `_CHECKERS`。规则函数的约定很简单：输入输出文本和规则 dict，返回 `CheckResult(type, passed, message)`。

**Q6：报告里的通过率是怎么算的？**
通过率 = 通过的检查项数 ÷ 检查项总数。报告同时给出「整条全部通过的提示词数」，两个数字一起看：一条提示词 6 项检查过了 5 项，通过率好看，但它仍然在失败清单里。

## 项目结构

```
prompt-tester/
├── prompt_tester/
│   ├── __init__.py     # 公开 API 导出
│   ├── __main__.py     # python -m prompt_tester 入口
│   ├── cli.py          # 命令行界面
│   ├── checks.py       # 质量检查规则
│   ├── models.py       # mock 模型 + OpenAI 兼容模型
│   ├── runner.py       # 清单解析、批量运行、结果汇总
│   └── report.py       # Markdown / JSON 报告生成
├── examples/
│   └── prompts.json    # 5 条示例提示词（虚构、通用）
├── tests/
│   └── test_prompt_tester.py
├── pyproject.toml
├── LICENSE             # MIT
└── README.md
```

## 运行测试

纯标准库 `unittest`，离线可跑（全部使用 mock 模型）：

```bash
python -m unittest discover -s tests -v
```

测试覆盖：各项检查规则、清单解析与校验、mock 全流程、报告生成、模型错误不中断整批、CLI 退出码。

## 许可

[MIT](LICENSE)
