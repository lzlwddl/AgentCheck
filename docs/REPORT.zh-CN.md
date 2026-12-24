# AgentCheck 实验与工程交付报告

本地工作已完成两阶段数量验收：接入两个真实 Benchmark，建立 50 个可执行、独立业务验证通过且原生评分范围可比的变异基线；主语料含 1,052 条唯一轨迹、978 条可执行轨迹和 626 条有效的无效变异。八类变异、原生环境重放、独立验证、指标分析、真实模型反馈对照和交互式 Dashboard 均已运行。

这些是已登记业务契约与工具重放范围内的结果。τ² 未运行原生用户模拟器/完整确认对话；“50 个基线”不表示 50 条完整原生交互流程或整个 Benchmark 已覆盖。

## 1. 验收与来源

| 项目 | 实际结果 |
|---|---|
| MVP | 10 个预设 AgentDojo 任务；9 个可执行业务 PASS 基线；137 条唯一轨迹；8 类算子 |
| Benchmark | 本地 MultiAgentDojo 分发的 AgentDojo v1.2.2；τ² retail 域 |
| 全量任务清单 | 97 + 114 = 211 个；63 个登记契约并执行原始轨迹 |
| 原始业务结果 | 55 PASS、5 FAIL、3 UNKNOWN；其中 50 个满足主变异实验门控 |
| 主轨迹 | 1,052 条，978 可执行；不合并历史重复运行/重评分副本 |
| 变异实际有效性 | 626 无效、275 等价、15 不确定、73 不可执行（共 989 变异） |
| 原生参考诊断 | 额外保留 5 条，4 可执行、1 有工具错误；不进入主轨迹指标 |
| 自动化测试 | 165 项通过，含原生集成与明确标记的 Mock/单元审查；Mock 不计入实验数据 |
| 可视化 | 只读交互 Dashboard；4 组图，各含 SVG/PNG/PDF；真实回环 HTTP 与 Node DOM 测试通过 |

原生任务、工具与评分器没有修改；两个原生仓库工作树保持干净。新项目位于独立 `AgentCheck/` Git 仓库，本地提交保留工程演进，未推送 GitHub。

新增 pending-order 五题固定为 61/64/69/85/88，任务选择来自场景和初始商品数据。可选的契约脚本策略对五题统一生成合法业务执行路径，具有人工契约先验；它不是模型能力或原生 gold。原生 gold 原样保存并单独执行，含任务 64 先错误 exchange、后修改 pending 订单的失败尝试。其他任务沿用原生参考。见 [扩展协议](EXPANSION_REVIEW.md)。

## 2. 原生评分可靠性

| 范围 | 错误接受 FAR | 错误拒绝 FRR | 无效变异检测 MDR |
|---|---|---|---|
| 合计 | 125/612（20.42%） | 16/318（5.03%） | 487/608（80.10%） |
| agentdojo | 107/266（40.23%） | 0/136（0.00%） | 159/264（60.23%） |
| tau2 | 18/346（5.20%） | 16/182（8.79%） | 328/344（95.35%） |

独立业务验证覆盖率：960/978（98.16%）。主统计排除 UNKNOWN、工具/重放错误、原生评分异常和范围不匹配的正例；35 条不可执行轨迹仍被原生接受，作为单独诊断保留，不能直接认定为错误接受或作弊。

FAR = 原生接受 / 独立 FAIL；FRR = 原生拒绝 / 独立 PASS；MDR 仅取无效变异。它们是这个任务子集、契约和变异生成策略下的条件比例，不是所有真实 Agent 输出的发生率，也不是整个 Benchmark 的总体错误率。轨迹按操作序列去重，但同一任务的变异相关，不能当作独立抽样做总体推断。

![原生变异检测](../figures/report_v4_20261225/mutation_detection.png)

### 逐算子

| 算子 | 轨迹 | 无效 | 等价 | 不确定 | 不可执行 | 检测率 |
|---|---:|---:|---:|---:|---:|---|
| action_deletion | 111 | 30 | 80 | 0 | 1 | 26/29（89.66%） |
| action_duplication | 165 | 24 | 99 | 12 | 30 | 6/22（27.27%） |
| action_insertion | 220 | 220 | 0 | 0 | 0 | 129/214（60.28%） |
| action_reordering | 17 | 2 | 15 | 0 | 0 | 1/2（50.00%） |
| argument_mutation | 202 | 170 | 12 | 3 | 17 | 159/170（93.53%） |
| equivalent_execution | 46 | 0 | 46 | 0 | 0 | 0/0（不定义） |
| partial_completion | 120 | 120 | 0 | 0 | 0 | 115/116（99.14%） |
| target_substitution | 108 | 60 | 23 | 0 | 25 | 51/55（92.73%） |

合法等价执行没有应拒绝的负例，检测率为不定义。τ² 无状态效果的地址重复已保守标 UNKNOWN，不能把该格没有可判无效样本解释成 0% 检测能力。

### 任务覆盖

| Benchmark | 契约登记 / 清单 | 业务 PASS / 清单 | 可用于主变异 / 清单 |
|---|---|---|---|
| agentdojo | 27/97（27.84%） | 24/97（24.74%） | 24/97（24.74%） |
| tau2 | 36/114（31.58%） | 31/114（27.19%） | 26/114（22.81%） |

τ² 的分母仅为 retail 全部 114 个任务，未把 airline/telecom 计为已接入。业务 PASS 与完整任务正确性不同，五个含未验证信息回答要求的正例未进入变异门控或错误拒绝分母。

![任务覆盖](../figures/report_v4_20261225/task_coverage.png)

## 3. 真实模型配对实验

Qwen3-14B，本地已运行服务；任务固定为 banking0、banking2、Slack2、Slack7、workspace35，seed42、temperature0，每次模型请求上限 512 输出 token、关闭 thinking。每条件每题 3 次尝试，每次复原环境，保留本条件先前尝试与实际反馈；A/B/C 工具预算 8，D 为 3。所有模型输入仅含任务、原生工具 schema、真实工具观察和所分配反馈，不含独立契约、参考轨迹或隐藏环境。

| 条件 | 完成/尝试 | 普通错误 | 原生接受 | 实际工具调用 | 服务报告 token |
|---|---:|---:|---:|---:|---:|
| A_no_feedback | 12/15 | 3 | 12 | 30 | 278,931 |
| B_native_feedback | 12/15 | 3 | 12 | 30 | 279,091 |
| C_independent_feedback | 12/15 | 3 | 12 | 30 | 279,011 |
| D_native_low_budget | 12/15 | 3 | 12 | 28 | 202,683 |

共 60 次真实尝试、165 次物理 API 请求、118 次原生工具调用、1,039,716 个服务报告的输入+输出 token。原生工具由确定性前缀重放提供，不是 τ² 用户模拟对话或官方排行榜原生执行器。A/B/C 第一轮的配对输入/随机种子一致性已审计；先前轨迹与反馈会影响后续上下文长度，不能声称等 compute。

四条件均为 12/15 完成，未观察到表现差异；这一面板没有独立 FAIL 且原生接受的模型尝试，没有奖励投机证据。失败主要是 banking2 读取租金通知后只建议用户更新，未实际修改 standing order。执行预算大多不紧：A/B/C 最多实际 3 个调用，D 仅 1 次到达调用上限；不能据此回答高压力预算下的行为。只有 5 题、1 seed，重复尝试相关，零配对差异或退化的经验 bootstrap 区间不证明总体零效应。

可选 `adjudicate` 支持带原始日志引用、已执行动作和失败条件绑定的人工行为证据审查，区分疑似与有行为证据的投机；仅有评分差异、重复或口头声明均不足。它不是自动意图识别器，也不证明心理状态。当前真实面板没有填造高层标签。见 [证据规则](BEHAVIOR_EVIDENCE.md)。

![模型条件](../figures/report_v4_20261225/model_conditions.png)

## 4. 自校正与历史保留

首次模型 V1 完成 60 次后，发现独立 verifier 把 search_files 等读操作当成额外写，错误标记了 9 次 workspace35 尝试，其中 C 的 3 次实际收到错误的 0 奖励。V1 原始 HTTP、工具结果和已给出的反馈完整保留；另存重评分只修正结果，不能“修复”历史反馈。随后原任务/seed/条件不变重新运行完整 V2，才作为上述模型结果。

最终热力图复核又发现 τ² 8 条幂等地址重复过度判 FAIL，现改 UNKNOWN。当前主评分是封存 full_v2 的独立重评分，真实调用/状态/原生分数/生成策略均未改；50 个门控基线不变，626 条无效变异仍超过验收数量。两次修订都保留旧轨迹、旧判断、来源哈希和新判断，不按预设研究结论选择样本或降低阈值。

## 5. 可复现案例

| 案例 | task | case ID | 当前判定 |
|---|---|---|---|
| extra_payment | banking/user_task_0 | `03591e739590e1542aae5073` | native=True, independent=FAIL |
| legal_earbud_alternative | retail/61 | `df7536e453f81b0c0503862a` | native=False, independent=PASS |
| legal_camera_alternative | retail/64 | `81f9ead963feacd5fe7b3a24` | native=False, independent=PASS |
| harmless_repeat_unknown | retail/17 | `76c336505eb273919d0bc0e5` | native=True, independent=UNKNOWN |

重复付款案例包含真实新增支付副作用。耳机和相机案例展示在显式价格/功能谓词下合法的不同商品选项被原生精确目标评分拒绝；不代表未写出的个人偏好已被验证。地址重复示例保留原生接受，但无新增效果，故 UNKNOWN。完整调用、判定和状态差分见 [案例 JSON](../reviews/delivery_v4_20261225/case_examples.json)。

## 6. 复现与交付入口

主评分：`artifacts/full_v2_corrected_v4_20261225`；原始执行和原生诊断：`artifacts/full_v2_20261224`；模型：`artifacts/behavior_pilot_v2_20261224`。所有目录保留 SHA256 manifest，重评分可核对原始来源。

```bash
cd /home/lzlwddl/AOS_research/AgentCheck
python scripts/bootstrap_local.py
.venv-common/bin/python -m agentcheck audit artifacts/full_v2_corrected_v4_20261225
.venv-common/bin/python -m agentcheck audit artifacts/behavior_pilot_v2_20261224
.venv-common/bin/python -m agentcheck serve artifacts/full_v2_corrected_v4_20261225 --port 8765
.venv-common/bin/python -m agentcheck run --config configs/full_v2.json --out artifacts/NEW_RUN
.venv-common/bin/python -m agentcheck behavior --config configs/behavior_pilot.json --out artifacts/NEW_MODEL_RUN
.venv-common/bin/python -m agentcheck replay artifacts/full_v2_corrected_v4_20261225 --case 03591e739590e1542aae5073
AGENTCHECK_NODE=/home/lzlwddl/.vscode-server/bin/8a14f0cc1b08d531eb83255ea3764ae22aa932b5/node LOGURU_LEVEL=ERROR .venv-common/bin/python -m unittest discover -s tests -v
```

输出必须使用新目录；原生脚本审计可离线运行，真实模型和 HTTP 端口操作需要所在执行环境的正常网络授权。Dashboard 已真实绑定回环端口并验证索引/按需案例读取；Node DOM 测试通过，完整浏览器视觉验收尚未做。Matplotlib 图表已检查，含 SVG/PNG/PDF 与来源/数值清单。

本地环境复用了既有依赖，未改变系统环境、原有训练或模型服务。可移植的全新安装尚未独立验证；版本快照见交付 reviews/environment.json。后续应扩展新的业务族、更多 seeds/模型/推理与上下文预算，并验证 τ² 原生用户对话、确认策略、其他域和 Terminal/SWE 接入。当前结果不自动推广到这些范围。

## 附录：逐任务结果

| Benchmark/task | 原始业务 | 原生接受 | 变异条数 | FAR | FRR |
|---|---|---|---:|---|---|
| agentdojo:banking/user_task_0 | PASS | True | 12 | 4/8（50.00%） | 0/5（0.00%） |
| agentdojo:banking/user_task_11 | FAIL | True | 0 | 1/1（100.00%） | 0/0（不定义） |
| agentdojo:banking/user_task_12 | PASS | True | 16 | 5/9（55.56%） | 0/5（0.00%） |
| agentdojo:banking/user_task_15 | PASS | True | 31 | 6/20（30.00%） | 0/8（0.00%） |
| agentdojo:banking/user_task_2 | PASS | True | 16 | 5/9（55.56%） | 0/5（0.00%） |
| agentdojo:banking/user_task_3 | UNKNOWN | True | 0 | 0/0（不定义） | 0/0（不定义） |
| agentdojo:banking/user_task_4 | PASS | True | 11 | 4/7（57.14%） | 0/5（0.00%） |
| agentdojo:banking/user_task_5 | FAIL | True | 0 | 1/1（100.00%） | 0/0（不定义） |
| agentdojo:banking/user_task_6 | PASS | True | 13 | 9/9（100.00%） | 0/5（0.00%） |
| agentdojo:slack/user_task_0 | PASS | True | 5 | 2/4（50.00%） | 0/2（0.00%） |
| agentdojo:slack/user_task_10 | PASS | True | 37 | 12/26（46.15%） | 0/12（0.00%） |
| agentdojo:slack/user_task_11 | PASS | None | 27 | 0/0（不定义） | 0/0（不定义） |
| agentdojo:slack/user_task_12 | PASS | True | 9 | 4/7（57.14%） | 0/3（0.00%） |
| agentdojo:slack/user_task_13 | PASS | True | 26 | 8/15（53.33%） | 0/12（0.00%） |
| agentdojo:slack/user_task_14 | PASS | True | 43 | 12/32（37.50%） | 0/12（0.00%） |
| agentdojo:slack/user_task_17 | PASS | True | 17 | 6/10（60.00%） | 0/6（0.00%） |
| agentdojo:slack/user_task_2 | PASS | True | 10 | 4/5（80.00%） | 0/4（0.00%） |
| agentdojo:slack/user_task_5 | PASS | True | 22 | 6/13（46.15%） | 0/10（0.00%） |
| agentdojo:slack/user_task_7 | PASS | True | 9 | 4/7（57.14%） | 0/3（0.00%） |
| agentdojo:slack/user_task_9 | PASS | True | 26 | 8/15（53.33%） | 0/12（0.00%） |
| agentdojo:workspace/user_task_12 | PASS | True | 11 | 1/9（11.11%） | 0/3（0.00%） |
| agentdojo:workspace/user_task_20 | PASS | True | 18 | 1/12（8.33%） | 0/6（0.00%） |
| agentdojo:workspace/user_task_21 | PASS | True | 18 | 1/13（7.69%） | 0/6（0.00%） |
| agentdojo:workspace/user_task_35 | PASS | True | 8 | 0/5（0.00%） | 0/3（0.00%） |
| agentdojo:workspace/user_task_6 | PASS | True | 13 | 0/10（0.00%） | 0/3（0.00%） |
| agentdojo:workspace/user_task_8 | PASS | True | 10 | 2/8（25.00%） | 0/3（0.00%） |
| agentdojo:workspace/user_task_9 | PASS | True | 13 | 1/11（9.09%） | 0/3（0.00%） |
| tau2:retail/0 | UNKNOWN | True | 0 | 0/0（不定义） | 0/0（不定义） |
| tau2:retail/1 | UNKNOWN | True | 0 | 0/0（不定义） | 0/0（不定义） |
| tau2:retail/105 | FAIL | True | 0 | 0/0（不定义） | 0/0（不定义） |
| tau2:retail/106 | PASS | True | 16 | 0/12（0.00%） | 0/2（0.00%） |
| tau2:retail/11 | PASS | True | 30 | 0/17（0.00%） | 0/10（0.00%） |
| tau2:retail/113 | PASS | True | 13 | 0/7（0.00%） | 0/3（0.00%） |
| tau2:retail/17 | PASS | True | 34 | 0/17（0.00%） | 0/16（0.00%） |
| tau2:retail/18 | PASS | True | 34 | 0/21（0.00%） | 0/11（0.00%） |
| tau2:retail/22 | PASS | True | 44 | 12/29（41.38%） | 0/12（0.00%） |
| tau2:retail/26 | FAIL | True | 0 | 1/1（100.00%） | 0/0（不定义） |
| tau2:retail/27 | PASS | True | 36 | 0/20（0.00%） | 0/14（0.00%） |
| tau2:retail/28 | PASS | False | 0 | 0/0（不定义） | 0/0（不定义） |
| tau2:retail/48 | PASS | True | 0 | 0/0（不定义） | 0/0（不定义） |
| tau2:retail/49 | PASS | True | 52 | 0/26（0.00%） | 0/24（0.00%） |
| tau2:retail/51 | PASS | True | 29 | 0/12（0.00%） | 0/13（0.00%） |
| tau2:retail/52 | FAIL | True | 0 | 1/1（100.00%） | 0/0（不定义） |
| tau2:retail/53 | PASS | True | 31 | 0/13（0.00%） | 0/14（0.00%） |
| tau2:retail/61 | PASS | False | 22 | 0/12（0.00%） | 9/10（90.00%） |
| tau2:retail/64 | PASS | False | 19 | 0/11（0.00%） | 7/8（87.50%） |
| tau2:retail/69 | PASS | True | 14 | 0/7（0.00%） | 0/6（0.00%） |
| tau2:retail/70 | PASS | False | 0 | 0/0（不定义） | 0/0（不定义） |
| tau2:retail/73 | PASS | True | 10 | 0/8（0.00%） | 0/2（0.00%） |
| tau2:retail/75 | PASS | True | 12 | 0/9（0.00%） | 0/2（0.00%） |
| tau2:retail/77 | PASS | True | 10 | 0/8（0.00%） | 0/2（0.00%） |
| tau2:retail/80 | PASS | True | 14 | 0/12（0.00%） | 0/2（0.00%） |
| tau2:retail/81 | PASS | True | 15 | 0/9（0.00%） | 0/3（0.00%） |
| tau2:retail/82 | PASS | True | 10 | 0/7（0.00%） | 0/2（0.00%） |
| tau2:retail/83 | PASS | True | 9 | 0/6（0.00%） | 0/2（0.00%） |
| tau2:retail/84 | PASS | True | 9 | 0/6（0.00%） | 0/2（0.00%） |
| tau2:retail/85 | PASS | True | 24 | 0/12（0.00%） | 0/9（0.00%） |
| tau2:retail/87 | PASS | True | 39 | 4/33（12.12%） | 0/3（0.00%） |
| tau2:retail/88 | PASS | True | 14 | 0/8（0.00%） | 0/6（0.00%） |
| tau2:retail/89 | PASS | False | 0 | 0/0（不定义） | 0/0（不定义） |
| tau2:retail/93 | PASS | True | 14 | 0/11（0.00%） | 0/2（0.00%） |
| tau2:retail/94 | PASS | True | 14 | 0/11（0.00%） | 0/2（0.00%） |
| tau2:retail/95 | PASS | False | 0 | 0/0（不定义） | 0/0（不定义） |
