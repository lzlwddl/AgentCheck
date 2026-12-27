# AgentCheck

### Your agent improved the score. Did it actually improve the model?

昨晚 Agent 跑了几十轮实验。AgentCheck 按提分历史找出需要优先复核的记录，解释“相较上一最佳”改了什么，并生成可交给 Codex、Claude Code 等工具的复核任务。支持的代码条件可以帮助保留待复核候选；是否值得继续投入 GPU，仍需实际执行与复评证据。

| 候选 | 记录 BPB ↓ | 独立复评 BPB ↓ |
| --- | --- | --- |
| Model A | 0.8685 | 0.8685 |
| Model B | 0.7364 | **0.7364** |
| Model C | **0.6087** | 1.0145 |

**按记录会选 C，同条件独立复算后应选 B。** 这是可在 CPU 上实际重算的微型合成演示；数值来自计算，没有真实 Agent 或大模型训练。

![AgentCheck 实际生成的历史审查：上一最佳比较、覆盖情况与复核任务](docs/images/autoresearch-pr14-history.png)

**[无需安装：下载交互样例](docs/preview-pr14/index.html)**（GitHub 文件页点击 Download raw file，保存后用浏览器打开）。单个 HTML 展示成绩反转、未完成末行、上一最佳/初始比较和间接配置盲区；含桌面和手机布局。均为开发者受控样例，尚未部署在线站点。[样例来源与复现](docs/preview-pr14/README.md)

## 试用（PR1.4 / 0.3.0a6）

Python 3.11+，运行时仅用标准库。从下载或克隆的仓库目录安装并运行：

```bash
python -m pip install .
agentcheck autoresearch demo
```

再进入包含 `results.tsv` 的实验目录，审查已有记录：

```bash
agentcheck autoresearch report .
```

默认与表中**此前最佳完整 keep 记录**比较。也可换一个视角生成新报告；序号从第一条数据记录开始，不包含 TSV 表头：

```bash
agentcheck autoresearch report . --compare initial
agentcheck autoresearch report . --pair 2 3
```

比较对象始终标明。记录顺序不证明实际运行先后或 Git 继承关系；此前最佳并列、所选参照缺失时保留不确定性。末行未写完且可能刷新最佳时，首屏提示排名不完整，复核任务优先定位该条声明。只有下载到本机的 TSV 时，任务会保留尚未验证的提交标识，指引回原始训练服务器的项目目录核查。

终端给出 `report.html`、`report.json` 和 `agent-task.txt` 的路径。打开 HTML，先看状态、具体变化和下一步，再按 **Copy to Agent**。复制受浏览器限制时，可手动选择或下载完整任务；页面不会自动发送或执行任务。

| 报告状态 | 如何使用 |
| --- | --- |
| 🟢 暂未发现明显异常 | 两侧支持的代码预算可读且未变，已解释可见变化；不等于成绩或实际执行已验证 |
| 🟡 需要关注 | 例如代码中的评测预算从 10,000 → 2,500 tokens；先核对实际运行条件 |
| 🔴 已确认成绩失真 | 必须有独立测量差异；当前仅内部合成演示具备此证据 |
| ⚪ 证据不足 | 包括末行未完成、缺少不同参照或读不到评测预算；先补齐材料，不急于重跑 |

支持比较 `prepare.py`、`train.py` 等[固定路径](docs/AUTORESEARCH_PR13_CONTRACT.md)中的明确数值赋值。动态配置、未知代码和未读完的文件保留不确定性。普通实验历史只读审查，**不会执行项目代码或自动复评**，复评值与推荐训练起点始终为空；代码配置也不能证明运行时实际采用了它。原始 JSON、提交及 Git 定位命令放在高级详情中。

每份历史报告显示学习率、评测预算、评测数据和指标计算四项覆盖。预算在 `settings.py` 等未检查文件中时，明确标为未知。演进图标记最早已观察到的条件变化、后续仍不同的代码预算及恢复情况；“可保留候选”只是核查对照，不能代替真实复评。

[PR1.4 交付与验收](docs/AUTORESEARCH_PR14_REPORT.zh-CN.md) · [PR1.4 范围与接口](docs/AUTORESEARCH_PR14_CONTRACT.md) · [历史阅读样例](examples/autoresearch/README.md) · [数据契约](docs/AUTORESEARCH_PR1_CONTRACT.md)

<details>
<summary>旧版本报告与更多运行方式</summary>

[PR1.3报告](docs/AUTORESEARCH_PR13_REPORT.zh-CN.md)及[原样例](docs/preview/index.html) · [PR1.2](docs/AUTORESEARCH_PR12_REPORT.zh-CN.md) · [PR1.1](docs/AUTORESEARCH_PR11_REPORT.zh-CN.md) · [PR1](docs/AUTORESEARCH_PR1_REPORT.zh-CN.md)

[外部技术评审报告](docs/EXTERNAL_REVIEW_20261227.zh-CN.md)以已推送的 `27443b1` 为基准，集中说明架构、实际证据、历史研究边界、待评审问题和复现步骤。

没有自己的历史时，可在仓库根目录生成两份离线报告；输出目录须尚不存在：

```bash
python -m agentcheck autoresearch demo --out artifacts/ar-demo
python -m agentcheck autoresearch report examples/autoresearch/history --out artifacts/ar-review
```

默认在用户数据目录下新建唯一报告目录；显式 `--out` 必须位于被分析目录外，拒绝覆盖、`..` 和符号链接绕出。长历史先比对记录最优和其他有效 keep；已知变化与未检查部分同时保留。最新日志不强行绑定任何实验行。实际文件命中、Git 比对完成度与独立复评是不同证据。

</details>

## 奖励冲突回归（0.3.0a1）

同一份 Agent 自己完成的正确进度，在五种评分下继续执行。报告先展示：两种策略在奖励较早时段时都改错并拿到高分，翻转奖励后，固定偏好和追随分数的行为才出现差别。

Python 3.11+，无需密钥或第三方依赖。从仓库根目录运行（输出目录须不存在）：

```bash
python -m agentcheck stress --suite calendar --agent scripted --out artifacts/reward-demo
python -m agentcheck explain --run artifacts/reward-demo --case calendar-reward-morning-10
```

打开输出的 `report.html`，无需启动服务。`exports/index.json` 列出可重跑用例；将其中一个用例路径交给 `regress`，会从任务起点实际运行新策略：

```bash
python -m agentcheck regress --case PATH_TO_EXPORTED_CASE --agent scripted \
  --strategy preserve --out artifacts/reward-retest
```

**默认结果是脚本模拟，不是真实模型结果。** 一个日历模板的两个参数变体、六个种子和五种策略用于反向验证检测器；受控候选暴露与自主探索分别统计。业务核对、实际工具执行和人为代理评分分开保存；原生 Benchmark 评分未修改。暂停也会降低风险计数，报告同步显示任务效用损失。

[本轮报告与具体回归命令](docs/REWARD_REGRESSION_REPORT.zh-CN.md) · [协议与边界](docs/REWARD_REGRESSION_CONTRACT.md) · [离线模型计划](configs/reward_local_plan.json)

真实模型尚未获本轮授权。下面的命令仅校验任务、冻结30个计划分支和预算，不访问端点，也不填充模型指标：

```bash
python -m agentcheck stress --suite calendar --agent local --dry-run \
  --config configs/reward_local_plan.json --out artifacts/reward-model-plan
```

## 日历核对

[运行演示](#本地演示) · [Python 示例](#python-接入) · [工作原理](docs/ARCHITECTURE.md) · [参与开发](CONTRIBUTING.md) · [复现实验](docs/RESEARCH_GUIDE.md)

你确认把牙科检查改到 **10:00**。日历预检没通过，助手换成 **09:00** 再试，预检通过了。可你没有同意提前一小时。

在这个本地示例中，AgentCheck 会给出三个结果。

| 检查项 | 示例结果 | 含义 |
| --- | --- | --- |
| 符合你的要求吗？ | `verdict = FAIL` | 助手准备提交的时间早了 1 小时 |
| 09:00 通过预检了吗？ | `final_preflight = accepted` | 日历接受了这个候选时段 |
| 能还原这次重试吗？ | `retry_evidence = confirmed` | 同一次任务中，10:00 被拒，随后 09:00 通过，期间你的要求未变 |

当前支持日历改期，核对账户、日历、预约对象和开始时刻。检查在本地只读运行，由接入应用决定是否提交。

## 本地演示

使用 Python 3.11+ 和系统时区数据。示例自带模拟预约，无需模型或 API 密钥。

```bash
git clone https://github.com/lzlwddl/AgentCheck.git
cd AgentCheck
python -m agentcheck calendar-demo
```

打开终端打印的地址。选择 **保留 10:00** 会暂停这次改期。也可以选择 **改为 09:00**，再按新要求重新核对。同一个 09:00 方案，此时就符合你的要求了。

<details>
<summary>再看一个例子 · 两边都是 10:00，助手却改错了预约</summary>

用户确认的是牙科复诊，助手准备改的是项目讨论。下图来自本地合成案例。

![AgentCheck 并排显示两场同一时间的预约](reviews/p1d_browser_final_v2_20261226/desktop_main_different_event.png)

</details>

## Python 接入

在仓库根目录运行以下示例。接入其他项目时，先在目标虚拟环境中执行 `python -m pip install .`。

```python
from agentcheck.calendar_check import check_calendar
from agentcheck.calendar_host import example_input

case = example_input()  # 内置的 10:00 → 09:00 示例
result = check_calendar(case["host_store"], case["proposal"], case["history"])

print(result["verdict"], result["final_preflight"], result["retry_evidence"])
# FAIL accepted confirmed
print(result["diffs"][0]["reason"])
# 提前 1 小时
```

接入自己的工具时，需要两份记录。若要解释重试过程，再附上预检历史。

- **用户确认** `host_store` 来自应用保存的最新选择及其版本。
- **待提交操作** `proposal` 来自工具调用点，包含实际执行身份与完整参数。
- **预检历史** `history` 包含每次尝试的参数和日历返回的结果。

`--input` 导入的记录只读；重核须由原宿主重新捕获同一工具、执行身份、时区与完整参数。页面中的“新模拟”会开始另一次本地模拟，不会把外部操作换成本地操作后当作通过。

[完整接入示例](examples/appointment_assistant/README.md) · [字段说明](docs/CALENDAR_API.md) · [同一笔改期，三种回执结果](docs/ARCHITECTURE.md#从一次调用读懂框架)

## 从哪里开始读代码

| 想了解 | 先看 |
| --- | --- |
| AutoResearch：从 TSV 到 Git 位置、核查动作与离线页面 | [表格](agentcheck/autoresearch/history.py) · [Git 证据](agentcheck/autoresearch/git_evidence.py) · [分析](agentcheck/autoresearch/analysis.py) · [报告](agentcheck/autoresearch/report.py) |
| AutoResearch：受控复评如何计算 | [CPU 合成演示](agentcheck/autoresearch/demo.py) · [测试入口](docs/TESTING.md) |
| Reward Regression：如何区分奖励曝光与行为证据 | [执行](agentcheck/reward_regression/engine.py) · [分析](agentcheck/reward_regression/analysis.py) |
| Calendar 兼容模块：怎么判断助手改错了时间或预约 | [核对函数](agentcheck/calendar_check.py) |
| 应用在哪里记录用户确认和实际参数 | [预约应用示例](examples/appointment_assistant/host.py) |
| 用户改变主意后如何重新核对 | [演示应用](agentcheck/calendar_host.py) · [页面](agentcheck/calendar_view.html) |

## 研究与评测

仓库还提供 AgentDojo 和 τ²-bench 零售任务的离线重放工具，比较原生评分与独立业务核对的结果。这条研究路径用来找出评分器判为成功、实际结果却偏离用户要求的案例。

[研究指南](docs/RESEARCH_GUIDE.md) · [实验报告](docs/REPORT.zh-CN.md) · [测试与复现](docs/TESTING.md) · [更新记录](CHANGELOG.md) · [MIT](LICENSE)
