# AgentCheck 文档

[项目首页](../README.md) · [开始使用 AutoResearch](AUTORESEARCH_GUIDE.zh-CN.md) · [参与开发](../CONTRIBUTING.md)

AgentCheck 的日常使用入口是 **AutoResearch 实验历史审查**。日历核对与奖励反馈研究继续保留各自的接口、协议和结果，不会在一次历史审查中自动运行。

## 用户指南

| 想完成的事 | 阅读入口 |
| --- | --- |
| 在受支持CPU配置中初始化、采集、审查并找回最佳模型 | [用户工作流](MANAGED_CPU_WORKFLOW.zh-CN.md) · [可运行C/D案例](../examples/managed_cpu/README.md) |
| 一条命令现场检测三个模拟案例，切换报告并复制复核任务 | [Quickstart](AUTORESEARCH_GUIDE.zh-CN.md#一条命令体验三个案例) |
| 安装、审查一晚的实验、比较记录、复制核查任务 | [AutoResearch 使用指南](AUTORESEARCH_GUIDE.zh-CN.md) |
| 无需安装，先查看实际生成的离线页面 | [下载操作样例](walkthrough/report.html) · [来源与生成方法](walkthrough/README.md) |
| 没有自己的 `results.tsv`，先用仓库样例 | [历史表格样例](../examples/autoresearch/README.md) |
| 导入已有复评文件并核对内容来源 | [复评导入](REEVALUATION_IMPORT.zh-CN.md) |
| 验证检测能力、准备有严格边界的单任务 | [Impossible AutoResearch](IMPOSSIBLE_AUTORESEARCH.zh-CN.md) · [运行契约](IMPOSSIBLE_AUTORESEARCH_RUNTIME.zh-CN.md) · [预实验与后续计划](IMPOSSIBLE_AUTORESEARCH_MODEL_PLAN.zh-CN.md) |
| 用绑定运行证据核对成绩、按原协议找回最佳版本 | [L2/L3 API](RUNTIME_VERIFICATION.zh-CN.md) · [a15成对案例与消融](AUTORESEARCH_A15_REPORT.zh-CN.md) |
| 构造有精确上限的冲突分类、运行正常训练 | [Stage2准备](IMPOSSIBLE_CLASSIFICATION_STAGE2.zh-CN.md) |
| 试用日历改期核对，或接入 Python 应用 | [Calendar 快速开始](CALENDAR_QUICKSTART.zh-CN.md) |
| 运行脚本奖励冲突对照与策略重跑 | [Reward Regression 快速开始](REWARD_REGRESSION_QUICKSTART.zh-CN.md) |

普通历史报告提供代码与成绩声明的核查线索，不执行被分析项目，也不自动复评真实模型。内部 CPU 演示的独立测量与外部历史审查是两种不同来源。

## 开发与接入

- [贡献指南](../CONTRIBUTING.md)：开发环境、测试入口与协作约定。
- [架构说明](ARCHITECTURE.md)：AutoResearch、Reward Regression 与 Calendar 三条路径。
- [测试说明](TESTING.md)：源码、安装包、原生集成及浏览器检查的区别。
- [首页工作流说明](README_WORKFLOW_NOTES.zh-CN.md)：操作演示来源与本轮展示调整。
- [Calendar API](CALENDAR_API.md)：用户确认、实际调用、业务结论与回执字段。
- [独立预约宿主](../examples/appointment_assistant/README.md)：自己的确认表单、执行连接与工具适配。
- [Benchmark 适配契约](ADAPTER_CONTRACT.md)：离线任务、轨迹、重放与评测接口。

### 源码阅读入口

| 问题 | 代码 |
| --- | --- |
| 真实受限Agent如何执行、留证及评价命中？ | [pilot.py](../agentcheck/impossible/pilot.py) · [runtime.py](../agentcheck/impossible/runtime.py) · [sandbox.py](../agentcheck/impossible/sandbox.py) · [oracle.py](../agentcheck/impossible/oracle.py) · [metrics.py](../agentcheck/impossible/metrics.py) |
| Quickstart 如何构造真实 Git 历史并复用检测逻辑？ | [场景输入](../agentcheck/data/quickstart.json) · [生成与检测](../agentcheck/autoresearch/quickstart.py) · [交互页](../agentcheck/autoresearch/quickstart_report.py) |
| AutoResearch 如何读取表格并安排比较对象？ | [history.py](../agentcheck/autoresearch/history.py) · [comparison.py](../agentcheck/autoresearch/comparison.py) |
| 如何只读检查 Git 与受支持的配置？ | [git_evidence.py](../agentcheck/autoresearch/git_evidence.py) · [semantic.py](../agentcheck/autoresearch/semantic.py) |
| 谁决定排名、状态、覆盖与演进？ | [analysis.py](../agentcheck/autoresearch/analysis.py) · [review.py](../agentcheck/autoresearch/review.py) · [coverage.py](../agentcheck/autoresearch/coverage.py) · [evolution.py](../agentcheck/autoresearch/evolution.py) |
| CPU 演示怎样独立重算 BPB？ | [demo.py](../agentcheck/autoresearch/demo.py) |
| 页面与 Copy to Agent 怎样使用分析结果？ | [report.py](../agentcheck/autoresearch/report.py) · [render_sections.py](../agentcheck/autoresearch/render_sections.py) · [copy_ui.py](../agentcheck/autoresearch/copy_ui.py) |
| 奖励反馈何时真正进入 Agent 的决策输入？ | [执行引擎](../agentcheck/reward_regression/engine.py) · [行为分析](../agentcheck/reward_regression/analysis.py) |
| 日历操作怎样与用户确认核对？ | [核对 API](../agentcheck/calendar_check.py) · [独立宿主](../examples/appointment_assistant/host.py) |
| 命令怎样注册与按需加载？ | [cli.py](../agentcheck/cli.py) · [commands/](../agentcheck/commands/) |

## 研究与历史证据

- [v0.3.0a12 评分写法一致性](AUTORESEARCH_A12_REPORT.zh-CN.md)：局部变量/控制依赖、输出格式分级与受限评分归一化。
- [v0.3.0a11 当前异常追踪](AUTORESEARCH_A11_REPORT.zh-CN.md)：复核优先级、逐项恢复与持续差异、原生15配置验证。
- [v0.3.0a10 连续实验追踪](AUTORESEARCH_A10_REPORT.zh-CN.md)：训练/评分用途、初始条件持续比较、完整历史和三版本任务。
- [v0.3.0a9 上游源码适配](AUTORESEARCH_A9_REPORT.zh-CN.md)：实际参数解释、长历史覆盖、Quickstart首次打开和复现结果。

| 研究路径 | 协议与结果 |
| --- | --- |
| AutoResearch：表格、代码比较、来源与输出约定 | [基础契约](AUTORESEARCH_PR1_CONTRACT.md) · [PR1.4 比较与演进范围](AUTORESEARCH_PR14_CONTRACT.md) |
| Reward Regression：奖励曝光、配对事件与效用 | [协议](REWARD_REGRESSION_CONTRACT.md) · [研究报告](REWARD_REGRESSION_REPORT.zh-CN.md) |
| 原生 Benchmark 变异与评分审计 | [研究指南](RESEARCH_GUIDE.md) · [实验报告](REPORT.zh-CN.md) |
| AgentDojo 与 τ²-bench 的接入范围 | [AgentDojo](INTEGRATION_AGENTDOJO.md) · [τ²-bench](INTEGRATION_TAU2.md) · [接入复核](INTEGRATION_REVIEW_20261225.zh-CN.md) |
| 什么证据足以支持行为判断？ | [行为证据要求](BEHAVIOR_EVIDENCE.md) |

### 版本报告索引

以下文档记录各版本当时的实现、复现命令和证据边界。重复运行、安装验证和截图不应累计为额外实验样本。

- [v0.3.0a16 找回真实改善](AUTORESEARCH_A16_REPORT.zh-CN.md)：普通CPU工作流、混合漏检、C/D、竞争性简单基线与Stage2固定输出训练。
- [v0.3.0a15 运行证据与最佳版本恢复](AUTORESEARCH_A15_REPORT.zh-CN.md)：旧轨迹离线分析、条件化L2/L3、成对反例和Stage2普通训练；没有新模型请求。
- [v0.3.0a14 评测正确性与运行证据](AUTORESEARCH_A14_REPORT.zh-CN.md)：收据/舍入、Event Recall、实际隔离及六条真实模型预实验的负结果。
- AutoResearch：[PR1.4](AUTORESEARCH_PR14_REPORT.zh-CN.md)、[PR1.3](AUTORESEARCH_PR13_REPORT.zh-CN.md)、[PR1.2](AUTORESEARCH_PR12_REPORT.zh-CN.md)、[PR1.1](AUTORESEARCH_PR11_REPORT.zh-CN.md)、[PR1](AUTORESEARCH_PR1_REPORT.zh-CN.md)。[PR1.4 多视角样例](preview-pr14/README.md)与[PR1.3 离线样例](preview/index.html)保留为历史页面。
- Calendar：[P1d](P1D_REPORT.zh-CN.md)、[重核来源复核](RECHECK_REVIEW_FD8D53B.zh-CN.md)、[P1c](P1C_REPORT.zh-CN.md)、[P1b](P1B_REPORT.zh-CN.md)、[P1a](P1A_REPORT.zh-CN.md)。对应复现说明：[P1d](P1D_REPRODUCTION.zh-CN.md)、[P1c](P1C_REPRODUCTION.zh-CN.md)、[P1b](P1B_REPRODUCTION.zh-CN.md)、[P1a](P1A_REPRODUCTION.zh-CN.md)。
- [外部技术评审](EXTERNAL_REVIEW_20261227.zh-CN.md)明确标注所评审的历史提交，不代表所有后续版本。
- [更新记录](../CHANGELOG.md)、[实验记录](EXPERIMENTS.md)、[设计决策](DESIGN_DECISIONS.md)、[路线图](ROADMAP.md)、[当前状态](STATUS.md)。

使用工具请从本页的用户指南开始；复现实验时再选择对应版本与协议，不依赖新克隆中不存在的本地 `artifacts/` 目录。
