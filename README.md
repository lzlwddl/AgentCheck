# AgentCheck

**Trust the experiment, not just the score.**

AgentCheck 是面向自主科研 Agent 的实验审查工具，帮助研究者发现异常提分、定位评测条件变化，并追溯实验结果的可信依据。

[快速开始](#quick-start) · [无需安装，查看报告](docs/walkthrough/report.html) · [使用指南](docs/AUTORESEARCH_GUIDE.zh-CN.md) · [文档](docs/README.md)

## What happened while you were sleeping?

**You went to sleep. Your agent ran 100 experiments.**

设想这样一个早晨：Agent 跑完一夜实验，报告验证损失降低了 15%。你准备继续投入 GPU，但上百次修改究竟改进了模型，还是改变了评测方式？

AgentCheck 读取已有成绩表与 Git 历史，帮你找到该优先复核的实验、看懂具体变化，再把核查任务交给你正在使用的 Coding Agent。

![运行审查命令，定位评测预算从10000降至2500，再点击Copy to Agent](docs/images/autoresearch-workflow.gif)

*100 次实验和 15% 提升是场景示意。上图使用 8 条可复现的构造记录，展示实际 CLI 输出回放和真实报告操作；未进行模型训练。*

[下载这份报告](docs/walkthrough/report.html)后用浏览器打开即可交互；[静态截图](docs/images/autoresearch-workflow.png) · [录制来源与复现](docs/walkthrough/README.md)。GitHub 文件页请选择 **Download raw file**。

## Quick Start

需要 Python 3.11+；读取代码变化还需要 Git。审查无需 GPU、模型 API 或密钥。在你的 Python 环境中，从仓库安装：

```bash
git clone https://github.com/lzlwddl/AgentCheck.git
cd AgentCheck
python -m pip install .
```

进入已有 AutoResearch 项目中包含 `results.tsv` 和 Git 历史的目录：

```bash
cd /path/to/your-autoresearch-project
agentcheck autoresearch report .
```

打开终端打印的 `report.html`。报告保存在单独目录，原实验记录保持不变。

只有 `results.tsv` 也能生成报告，缺少的代码证据会明确标出。没有自己的实验历史时，可以先打开上面的免安装报告。[输入格式、比较选项与常见问题](docs/AUTORESEARCH_GUIDE.zh-CN.md)。

## 从一次提分，到下一步行动

1. **找到该查的实验。** 报告默认把最佳记录与它之前的最佳结果比较，明确列出双方；未写完的末行会提示排名不完整。
2. **看懂发生了什么。** 例如评测预算从 **10,000 → 2,500 tokens**，同时显示文件位置、参数前后值和未能核实的部分。
3. **交给 Agent 复核。** 点击 **Copy to Agent**，把任务粘贴给 Codex、Claude Code 或其他工具。任务包含实验标识、比较对象、已知变化和需要补齐的证据；先只读核查，重新评测前确认算力与成本。

你也可以对照首条有效记录，或指定两条实验记录：

```bash
agentcheck autoresearch report . --compare initial
agentcheck autoresearch report . --pair 2 3
```

每次生成一份新报告。序号从第一条数据记录开始，不包含表头。

| 报告告诉你 | 下一步 |
| --- | --- |
| 🟢 已检查的评测配置未发现异常 | 在已检查范围内继续核查候选；成绩仍未独立验证 |
| 🟡 发现可能影响成绩可比性的改动 | 查看参数变化，核对两次实际运行条件 |
| ⚪ 缺少必要核查证据，暂时无法判断 | 补齐记录、Git 历史或配置来源 |
| 🔴 已确认成绩失真 | 查看独立测量差异；当前此能力仅用于内置合成复算演示 |

当前检查覆盖支持文件中的静态配置；`settings.py` 等间接配置、评测数据和实际执行可能仍未知。报告会明确显示这些缺口。代码变化不能证明成绩失真，也不能证明 Agent 有作弊意图。[检查范围](docs/AUTORESEARCH_GUIDE.zh-CN.md#检查范围与未知)。

## Why AgentCheck?

**AI agents are getting better at optimizing metrics. AgentCheck helps you verify what they actually optimized.**

AI Agent 越来越擅长优化指标，AgentCheck 帮助你查清它究竟优化了什么。

Reward Hacking 是项目的研究动机：奖励指标与真实目标不一致时，更高的分数可能来自对评分方式的利用。**同一个模型，仅仅改变评分方式，就可以从最后一名跃升至第一名。** 这在我们的[微型合成复算演示](docs/preview-pr14/demo/report.html)中可以重现。

面向日常实验，AgentCheck 目前提供代码变化审查、异常定位与复核任务。真实训练成绩的独立复评仍在后续路线中；最终判断需要实际运行和产物证据。

## Learn more

- [使用指南](docs/AUTORESEARCH_GUIDE.zh-CN.md)：输入格式、缺少 Git、比较视角与 Copy to Agent。
- [开发与接入](CONTRIBUTING.md)：架构、接口及贡献方式。
- [文档目录](docs/README.md)：研究动机、实验报告、验证记录及已有日历核对工具。
- [路线图](docs/ROADMAP.md) · [更新记录](CHANGELOG.md) · [MIT License](LICENSE)
