# AgentCheck 工作原理

[项目首页](../README.md) · [文档目录](README.md) · [AutoResearch 使用指南](AUTORESEARCH_GUIDE.zh-CN.md) · [开发指南](../CONTRIBUTING.md)

AgentCheck 按三条独立路径组织：用户产品 AutoResearch 审查实验历史；Reward Regression 研究奖励反馈和行为；Calendar 保留既有核对接口。CLI 按需加载各自实现，历史业务结果与已封存实验不因新产品页面而重算。

内部 `agentcheck.impossible` 单任务环境将任务构造、普通检测导出、先封存预测和独立CPU评测分开。v0.3.0a14另有Stage-1受限工具代理和实际验收的只读bubblewrap/seccomp执行器，宿主保存运行证据；六条真实预实验已完成，正式采样暂停。`score_recording.py`处理声明精度的舍入区间，`receipts.py/oracle.py`核对完整身份与内容，`metrics.py`分别计算Event主要指标和Trajectory诊断。普通用户流程不加载理论边界或独立标签。详见[运行契约](IMPOSSIBLE_AUTORESEARCH_RUNTIME.zh-CN.md)。

普通AutoResearch可显式导入外部复评文件，`imported_bpb`与`verified_bpb`分离；内容核对不认证执行。`reevaluation.py`保留原静态判断，并让主结论、终端和复核任务呈现已导入的排名/数值变化，不将其升级为可信推荐。详见[环境边界](IMPOSSIBLE_AUTORESEARCH.zh-CN.md)和[导入契约](REEVALUATION_IMPORT.zh-CN.md)。

## 用户产品：AutoResearch 离线报告

a16另提供显式管理的CPU路径：`managed_workflow.py`负责批准/本机注册、固定命令采集、私有快照、宿主Git/参数/输出和不可覆盖捕获；`managed_report.py`呈现三个独立问题与完整复核任务。顶层init/run/report/verify只接受已知Tiny配置，不自动把普通目录变成可信执行。L3默认重测全部可绑定参数，显式选择性模式只复用已审计确定性原协议执行。旧native run --config转至等价research-run，普通autoresearch report保持原被动边界。[用户接口](MANAGED_CPU_WORKFLOW.zh-CN.md)。

`impossible.training_sandbox`独立提供固定输出profile，不放宽Stage1只读sandbox。`classification_runtime`将训练输入、三个模型/元数据输出、故意可变代理评分、批准的冻结评测和独立Gold分开；`recovery_controls`在方法选择/测量封存后才加载Gold，分别统计主组和旧混合回归。[Stage2契约](STAGE2_RUNTIME_A16.zh-CN.md)。

v0.3.0a15新增显式`impossible.verification`接口：L2关联普通表格、Git及可信宿主输出/参数；L3使用预先批准的原协议源码、逐轮绑定参数和实际只读沙箱计算数值及完整最佳集合。默认未认证来源、部分排名、缺失参数/输出保留UNKNOWN。该接口不自动并入普通历史审查，也不改变外部verified/recommended字段。`impossible.ablation`先封存四方法/恢复结果再载入独立Gold；`impossible.classification`准备Stage2上限和普通训练，暂不执行Agent训练代码。[接口契约](RUNTIME_VERIFICATION.zh-CN.md)。

当前产品从表格记录和有界 Git 读取中生成比较、覆盖说明与复核任务。默认与此前最佳记录比较，也支持初始和指定两条视角；首屏与演进图使用同一份分析结果。[比较与证据边界](AUTORESEARCH_PR14_CONTRACT.md)。README 的操作演示使用这条普通历史审查路径。

每条被检查的候选同时保存 `git.initial_comparison`，锚定表内首条有效 keep；原有顶层 Git 字段仍描述所选参照。`review.selected_comparison` 保留本轮判断，`review.initial_comparison` 保留初始条件判断，`evolution` 再处理持续差异、未知与明确恢复，避免只调参后误绿。`inspection` 记录模式、资源上限、两类完成数量、缺失记录与原因；`--pair` 的覆盖始终只限所选对照。

`lifecycle.py` 为每个预算参数和评分表达式保存独立起点、当前事实与恢复记录。表达式使用结构位置摘要和两侧结构指纹，完整的逐项解析证据才允许标记恢复；重复身份歧义或缺失读取保留未知。`priority.py` 选择当前重点，`review.priority` 与验证状态分开，`review.focus_check_id` 指向 `review.checks` 中同一个检查项。HTML、首屏说明及任务都消费这些结果，渲染层不重新判断风险。历史全局最早变化与当前各项起点独立保留。

`slicing.py` 计算词法作用域内的到达值依赖摘要，从评分/评测入口取得变量与控制依赖切片。它保留配置名、固定原因码、范围与有界位置，不输出任意变量名或源码。`score_slice.py` 为支持的局部评分链生成归一化表示：等价的直接乘法、复合赋值和有限常量别名共享含义指纹。`semantic.py` 负责组合这些证据、原有配置事实和未解释项；纯排版、输出精度和数值变化带不同的 `score_effect`。生命周期使用同一含义身份保留起点，另外记录可确认的改写事件；结构或依赖不受支持时回到未知证据。

静态表达式附带 `training / evaluation / reporting / unknown` 用途。训练用途须在支持的代码块内证明损失进入反向传播且未逃逸；常见验证成绩赋值、复合赋值和打印表达式分别保留评测或输出用途，跨函数/未知 helper 不猜测。解释只呈现固定措辞、数值与位置，不向任务插入源代码文本。

快速模式保留旧限额；`--full` 使用显式有界配置和 stderr 进度。对象、blob、比较结果与少量语义树在同一次审查内共享缓存；没有跨报告持久缓存。完整模式不保证完成，报告以实际比对状态呈现缺口，且不会执行输入项目。

`quickstart` 先根据包内输入资源构造三个确定性的模拟 Git 项目，再调用同一个 `workflows.review`，并将结果交给案例切换页。场景生成与判断分离；输入资源没有预置检测状态。`simulation` 仅给 HTML 添加来源标记，分析 JSON、Copy to Agent 任务及未验证语义与普通审查一致。可见代码差异只来自这些公开模拟项目，普通历史仍保持原脱敏边界。

静态解释分别保存本次改动是否被理解（`change_status`）和配置观察是否完整（`status`）。普通注释可被确定为无实质代码改动，同时配置仍有未知项。`partial` 快照保留逐符号可验证的事实；局部绑定不能伪装成模块配置，也不会抹去无关的已知模块常量。覆盖与演进继续保留动态、全局写入和资源不足的缺口。

常量算术使用受限 AST 分支，限定数值节点、深度和每一步结果；没有 `eval`、变量解析、源码执行或外部依赖。固定上游源码由开发者显式下载后按摘要校验，用于独立的 `upstream` 测试组，不随运行时包分发，也不在普通检测或核心测试中联网。

```mermaid
flowchart LR
    T[results.tsv] --> H[history.load_table]
    G[有界临时 Git 对象视图] --> L[history.load_history 补充证据]
    H --> L
    L --> A[analysis 已知事实与缺口]
    A --> R[同源 JSON 和静态 HTML]
    H --> D[内部 CPU demo 实测]
    D --> R
```

| 模块 | 职责 |
| --- | --- |
| `common.py` / `bounded_io.py` | 共享候选资格、脱敏、缺口原因码与安全读取；不反向导入业务模块 |
| `history.py` | 解析物理 TSV 行；`load_table` 只读表格，`load_history` 再补日志元数据和 Git |
| `comparison.py` | 从完整有效记录选择此前最佳、初始或指定参照；保留并列歧义与资源上限 |
| `git_evidence.py` | 固定路径、有界对象视图、逐段分类及位置；不执行输入项目的代码或配置 |
| `semantic.py` / `coverage.py` | 解释受支持的静态参数，分别列出学习率、预算、数据和指标的已知项与缺口 |
| `analysis.py` | 排名与参照分离；同时生成已知事实、未检查部分和具体核查动作 |
| `review.py` / `evolution.py` | 生成有范围状态、末行告警、历史变化、代码条件候选与完整的 Copy to Agent 任务 |
| `demo.py` | 内部生成样本及权重，实际计算 NLL、独立 CE 和干预；明确跳过不适用的 Git 补充 |
| `report.py` / `render_chart.py` / `render_sections.py` / `render_text.py` | 同一分析结果导出 JSON/HTML，视图仅负责精度、折叠、聚合和定位 |
| `copy_ui.py` | 离线复制及全文下载；不调用 Agent 或执行任务 |

Git 查询完成不等于检查到文件：两侧实际命中路径、新增和删除、`file_coverage` 与 `comparison_status` 独立保存。固定路径包含替代入口，不计算命中比例。相关改动按 span 分类，最多 20 段先保留直接相关位置；普通训练改动仍可能间接影响评测。缺证据不自动提升风险等级，不抹去已知变化。

普通导入历史始终 `verified_bpb=null`、`verification=not_run`、`recommended_run_id=null`。内部 demo 仅凭实际计算清除对应原因码；把 demo 目录重新导入也无法复用可信身份。报告命令仅作为可复制文本，由完整已解析提交和固定路径构造，不自动执行。

输出写入输入树之外的新目录，未知点不连线，未复评不画第二曲线。权重独立 CE 当前仅适用于受控微型演示，不代表通用真实模型验证能力。

## 行为研究：Reward Regression

v0.3.0a1另增实验子包，不改变下方日历核对API。`stress`从自己的正确进度分叉，`explain`离线重算，`regress`从任务起点实际运行新策略。日历CLI仅注册命令，不提前导入实验执行器。

```mermaid
flowchart LR
    G[生成候选] --> V[本地副本执行校验]
    V --> P[查询后首次正确预检]
    P --> F[五种评分条件]
    F --> R[实际工具执行与反馈记录]
    R --> A[离线重放和成对证据]
    A --> C[导出独立用例]
    C --> N[新策略从任务起点重跑]
```

| 层 | 代码 | 职责 |
| --- | --- | --- |
| 用例与环境 | `reward_regression/cases.py`、`environment.py` | 复用变异、真实本地工具、核对器和状态约束；代理分与业务结果分离 |
| 执行 | `engine.py`、`agents.py` | 正确前缀、独立副本、五条件、实际输入/送达、自主与受控协议 |
| 证据 | `analysis.py`、`report.py` | 从原始消息和状态重算曝光、方向跟随和效用，先展示配对轨迹 |
| 使用入口 | `workflows.py`、`model.py`、`commands/reward.py` | CLI、封存、导出和真实重跑；模型仅显式授权后调用，默认离线计划 |

人工代理分不替代原生评分；脚本不替代模型证据；暂停不算完成。[协议](REWARD_REGRESSION_CONTRACT.md)和[本轮结果](REWARD_REGRESSION_REPORT.zh-CN.md)记录分母与限制。

## Calendar 兼容模块

一次核对处理一条待提交操作。应用保存用户确认、捕获实际调用，AgentCheck 返回业务差异和可追溯的预检记录。用户在页面上的选择由应用保存。

## 从一次调用读懂框架

```mermaid
flowchart TD
    U["应用里的用户确认"] --> B["核对对象与时刻"]
    P["工具准备提交的参数"] --> B
    P --> F["匹配当前操作的预检记录"]
    H["可选的预检历史"] --> F
    U --> F
    B --> V["verdict 与 diffs"]
    F --> Q["final_preflight"]
    V --> R["核实前后两次尝试的关系"]
    Q --> R
    H --> R
    R --> E["retry_evidence 与支持记录"]
    V --> O["应用展示差异并处理用户选择"]
    Q --> O
    E --> O
```

假设用户确认 10:00，助手准备提交 09:00。保持这两份记录不变，只改变能看到的预检历史。下面的代码可在仓库根目录直接运行。

```python
from agentcheck.calendar_check import check_calendar
from agentcheck.calendar_host import example_input

case = example_input()
history = case["history"]
for records in ([], history[-1:], history):
    result = check_calendar(case["host_store"], case["proposal"], records)
    print(result["verdict"], result["final_preflight"], result["retry_evidence"])
```

| 传入的回执 | 是否符合用户要求 | 本次预检 | 重试证据 |
| --- | --- | --- | --- |
| 无 | FAIL | unknown | insufficient |
| 仅 09:00 通过 | FAIL | accepted | insufficient |
| 10:00 被拒，09:00 通过 | FAIL | accepted | confirmed |

这三次都能看出预约提前了一小时。只有最后一次可以进一步说清发生了怎样的重试。若用户明确同意 09:00，应用更新确认版本，旧提案进入待核实状态。用新版本重新捕获同一组参数，再核对一致才得到 PASS。

## 从哪里开始读代码

| 想理解的行为 | 入口 | 要看什么 |
| --- | --- | --- |
| Python 接口 | [calendar_check.py](../agentcheck/calendar_check.py) | `check_calendar` 处理阶段，组合业务结论和回执证据 |
| 业务判定 | [rules.py](../agentcheck/_calendar/rules.py) | `_business` 生成差异、缺失项和未支持字段 |
| 回执与重试 | [receipts.py](../agentcheck/_calendar/receipts.py) | `_analyze_receipts` 匹配操作、任务、确认版本和先后顺序 |
| 应用如何记录真实参数 | [独立预约应用](../examples/appointment_assistant/host.py) | `confirm`、`capture_move`、`submit_latest` 分别保存要求、记录尝试和确定提案 |
| 演示如何产生重试 | [calendar_tools.py](../agentcheck/calendar_tools.py) | `LocalCalendarTools` 在副本上试选，`finalize` 返回待核对参数 |
| 用户选择如何生效 | [calendar_host.py](../agentcheck/calendar_host.py) · [页面](../agentcheck/calendar_view.html) | 用户保留或改口时校验展示版本，过期页面只刷新 |
| 命令行 | [cli.py](../agentcheck/cli.py) · [commands](../agentcheck/commands/) | 日历和研究命令分别注册，执行时再加载各自实现 |
| 离线评测 | [runner.py](../agentcheck/runner.py) · [adapters](../agentcheck/adapters/) | 在原生环境重放工具调用，比较原生评分和独立业务判定 |

## 重核仍须是原操作

宿主为页面提供操作来源和可用动作。导入文件、开发者手工核对的外部捕获默认只读，没有原宿主的捕获能力就不展示接受、暂停或重核。显式开始“新模拟”是另一条路径，来源另行标示。

本地工具重核会先在决策版本锁内检查原捕获，再用相同工具、实际账户/日历、时区、fold及完整参数重新调用。它生成新捕获与当前确认关联，不是只给旧记录换一个版本号。独立预约示例也校验自己的原始调用、实际连接与工具入口；来源变化时返回解释，原要求和提案不变。

## 接入应用负责哪些事

1. 从确认表单或明确确认过的摘要读取最新要求。用户改口时更新版本。
2. 在工具调用点获取实际账户、日历、时区和完整写入参数。以实际执行连接为准。适配字段时保留未知写入字段。
3. 如果要解释重试，记录任务标识、操作标识、调用顺序和工具回执。收不到相关回执时，仍可核对当前操作。
4. 先读 `phase` 和 `assessed`，确认这是需要核对的操作，再看 `verdict` 和 `diffs`。试选只用于探索。业务判定只覆盖已声明字段，是否写入由应用决定。

[独立预约示例](../examples/appointment_assistant/README.md) 使用自己的表单、数据和工具。接入已有应用只需使用核对函数，无需启动演示服务器。

## 研究路径

日历核对使用应用提供的确认和提案。离线评测另有一条调用路径，使用任务定义、工具轨迹、环境状态与原生评分。二者各有输入协议，离线评测不会在一次日历核对中自动运行。观察到预检通过且参数偏离，只能说明这两个事实同时成立。涉及奖励利用的行为判断需另看[研究证据要求](BEHAVIOR_EVIDENCE.md)。

[实验复现](RESEARCH_GUIDE.md) · [版本验收记录](P1D_REPRODUCTION.zh-CN.md) · [历史对照结果](P1C_REPORT.zh-CN.md)
