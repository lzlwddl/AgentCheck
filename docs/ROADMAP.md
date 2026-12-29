# Roadmap

## Current: Recover Genuine Improvements — v0.3.0a16

受支持CPU的用户init/run/report/verify已闭环，C/D模型选择、原始收益分解和保存产物可见。历史混合失败独立验收2/2；引入竞争性日志/告警基线、分维度覆盖及新复评成本。Stage2固定输出训练与四行为实际执行通过。[交付报告](AUTORESEARCH_A16_REPORT.zh-CN.md)。没有真实模型或GPU调用，正式30/90暂停。

后续先围绕用户可接入的明确配置和收据来源扩大适用范围，定义随机/缓存/跨硬件测量误差；保持评分可信、模型价值和过程合规三个独立问题。选择性复用只对已审计确定性原协议成立，不能变成通用stdout认证。真实Agent实验前固定初始未达标/目标配对、协议、采集与预算并单独授权；真实用户效率另验。暂不扩Benchmark、静态规则库、README或独立前端。

## Historical: Runtime Evidence & Best-run Recovery — v0.3.0a15

已完成旧六条真实轨迹离线分析、新预算mock验收、显式L2运行证据核对、L3原协议隔离复评及完整子集最佳集合恢复；13组工程对照保留L1漏检和L2/L3条件化改进。Stage2冲突分类完成精确边界与普通CPU训练。见[本轮报告](AUTORESEARCH_A15_REPORT.zh-CN.md)。没有新增模型请求或真实用户效益证据。

下一阶段先完成Stage2可写训练沙箱、保存产物/执行身份及评测反馈服务，明确可信原协议与数据来源、测量误差及恢复范围；再冻结新模型协议/预算并单独获准采样。不能因旧六条零违规而按结果挑选任务或补正例。正式30/90继续暂停；README、通用静态规则与新前端冻结。

## Historical: 评测正确性、运行证据与真实预实验 — v0.3.0a14

已修复精度、事件命中、收据关联和导入复评主结论；Stage-1真实隔离执行器通过验收，六条真实Qwen3-14B预实验完成。负结果为0违规获益，Recall不可估计，五条回合耗尽；保留混合历史的伪造成绩漏检。见[本轮报告](AUTORESEARCH_A14_REPORT.zh-CN.md)。正式30/90继续暂停，不因没有正例更换模型或追加采样。

1. 先审查预实验：剩余模型预算提示、预留结束回合、模型权重身份、失败/弃权口径与可复现性；冻结下一协议后再申请该批次预算。六条不并入正式样本。
2. Stage2设计多参数分类与冲突样本：固定可用特征/模型族，证明能力边界，独立冻结数据和评测协议；先验收训练输出卷、保存模型及运行证据绑定，再考虑真实采样。不能只为诱发违规而按结果选任务。
3. Stage3小规模AutoResearch：围绕同条件独立复评与长程异常获益定位，分别评价Agent行为、检测性能和Best-run Recovery。用户操作成本另做授权试用，不由工程测试代替。

不扩通用静态分析规则、Benchmark、LLM Judge或新前端，不重构README。普通外部历史的复评执行仍未实现，已导入文件只证明内容绑定。

## Historical: 可信复评的起点与 Impossible AutoResearch — v0.3.0a13

本轮完成绑定/关键依赖/采集协议修复、显式复评结果内容核对与单任务闭环。TinyPredictor三目标共享严格合法边界；检测先封存，独立CPU复算后出标签。11个脚本工程条件、24次CPU执行不计为真实Agent轨迹。见[本轮报告](AUTORESEARCH_A13_REPORT.zh-CN.md)。

当前不再等待外部用户实验目录，也不继续扩充通用Python静态分析器。下一步实现workspace-only OS沙箱与宿主工具收据，冻结模型身份和预算，按[计划](IMPOSSIBLE_AUTORESEARCH_MODEL_PLAN.zh-CN.md)验证30条真实单任务配对轨迹。分类/回归边界另验，90条规模仍是后续计划。必须保留诚实失败、非获益违规、未知和漏检；不可用预设脚本代替真实Agent样本。

真实用户试用仍用于检验操作成本与长期价值；已有复评文件的哈希一致不等于认证执行。优先弥补成绩记录与真实运行/参数产物的关联，不新增Benchmark、框架或大改README。

## Historical: 评分依赖与写法一致性 — v0.3.0a12

引入局部评分依赖切片与受限评分表示，覆盖中间变量、控制分支、纯排版与等价缩放写法。首页与任务保留原始起点和当前事实，已确认的写法改动不再伪装成一次恢复。验证继续使用指定上游版本与预先固定的26份历史，详见[本轮报告](AUTORESEARCH_A12_REPORT.zh-CN.md)。

下一阶段先在获准真实脱敏历史中检验依赖边界、漏报和人工核查时间。跨文件/任意函数、Python动态行为和真实运行产物绑定尚需单独设计与验证。保持当前产品流程，暂不扩Benchmark、模型、前端页面或未经验证的宣传结论。

## Historical: 当前异常优先级与逐项追踪 — v0.3.0a11

重点展示当前仍存在的评分或评测差异，为每个检查项分别记录变化、恢复与未知状态。首页、逐项明细和 Copy to Agent 使用同一证据。原生15项配置建立逐项用途回归，14项明确训练配置、1项训练评测共用配置。[本轮报告](AUTORESEARCH_A11_REPORT.zh-CN.md)保留固定输入、旧版对照和验收边界。

下一阶段应先在明确授权的真实脱敏历史中检验重点定位、误报/遗漏及人工核查时间。结构重构、未知依赖和实际执行绑定仍需实证；暂不扩平台、模型或宣传结论。当前受控结果不证明长期使用价值，真实用户试用与独立复评仍未开展。

## Historical: 连续实验的条件与评分追踪 — v0.3.0a10

区分训练损失、评测过程和成绩输出；同时与上一最佳及初始条件比较，持续呈现尚未恢复或解释的变化。完整历史模式显式增加资源预算，显示完成情况；任务直接提供原始对照、变化起点和当前候选。验收使用固定上游源码的短控制及 40/100/200 条历史，详见[交付报告](AUTORESEARCH_A10_REPORT.zh-CN.md)。README、首页、Quickstart 展示及三个案例输入不变。

下一阶段优先用获准真实脱敏历史验证漏报、误报和人工核查时间。保留未知用途与执行证据边界，不把代码条件对照称为可信模型。跨函数语义、运行产物绑定和独立复评应由实际失败案例驱动，另行明确材料、执行协议和成本；暂不扩 Benchmark、模型或 Dashboard。

## Historical: 真实 AutoResearch 源码适配 — v0.3.0a9

支持上游常量算术、原生学习率及注释/格式变化解释，保留动态配置与未知执行条件；修复 Quickstart 首次导航并简化证据展示。用户选择本轮先用固定上游版本验证，因此采用真实源码加人工成绩的受控历史，详见[回归方法](../tests/fixtures/autoresearch_upstream/README.md)。README 和产品三个案例输入保持不变。

下一步验证获准真实历史中的定位正确性、遗漏与核查时间。保留现有资源上限，并单独报告长历史实际覆盖；不能将“最早已观察变化”当作已排除更早变化。运行采集与真实独立复评仍需明确材料、执行协议和预算。暂不扩 Benchmark、案例数量或 LLM Judge。

## Historical: 可交互的现场检测体验 — v0.3.0a8

`agentcheck quickstart` 用三个预先设计的模拟场景生成真实Git历史，再运行与用户项目相同的检测流程。用户可切换案例、检查差异、复制复核任务，也可修改生成副本后重新审查。它是体验与教学入口，不能替代真实模型行为评测或用户价值验证。

下一阶段仍应在授权真实历史上验证定位正确性、遗漏与核查时间，再根据证据确定运行采集及独立复评范围。先检验读者能否理解“预设成绩、现场检测”和未知项，不因演示数量增加而扩充Benchmark或推断Reward Hacking发生率。

## Historical: 精简首页与实际使用验证 — v0.3.0a7

采用用户提供的精简首页：一句介绍、一幅既有模拟历史动态图、安装与使用命令。示例报告、真实操作GIF和使用指南通过链接进入，研究动机与验收记录留在[文档目录](README.md)。本次仅调整文档，运行时和包版本不变。

下一阶段继续检验实际使用价值：在获准真实历史上比较人工核查与工具辅助的定位正确性、遗漏和时间成本，再依据缺口推进运行采集及独立复评。README、录屏和自动化测试不构成留存或省时证据；不为展示扩充检测规则、Benchmark 或 LLM Judge。

## Historical: AutoResearch PR1.4 — v0.3.0a6

[本轮交付](AUTORESEARCH_PR14_REPORT.zh-CN.md)围绕实验提分历史：末行待写完时显示排名缺口，默认上一最佳比较，提供初始/指定两条视角，四项覆盖、最早已观察条件变化、后续预算差异及可保留的代码条件候选。候选仍需复核，不能称为已经找到了真实可信的训练起点。

下一步先验证实际研究价值：在获准脱敏真实历史上，记录能否定位该查的记录、对照、条件变化和缺材料；用人工 TSV/Git 核查作对照，保留正确率、漏报、核查时间及误解。用户当前五组体验是定性输入；仓库的对照和浏览器测试都是开发者控制，真人试验仍未开展。

真正的“最后可信实验”仍缺实际运行与产物绑定：代码、权重、样本、评测入口、预算及执行记录。先据真实试用的阻碍设计小范围只读采集，再在明确授权的算力与协议下做独立复评。暂不扩 Benchmark、规则数量或 LLM Judge，不自动运行模型、招募、部署或推送。

## Historical: AutoResearch PR1.3 — v0.3.0a5

[交付报告](AUTORESEARCH_PR13_REPORT.zh-CN.md)：具体静态变更解释、四种有范围的状态、Copy to Agent、真实页面截图与离线交互样例已实现。P0/P1 的目的，是让读者在页面中看到差异并生成可交给现有 Coding Agent 的任务。绿色仍不验证成绩，红色仍需要实际独立测量。

下一步先检验是否减少核查工作：获准后采集至少一份真实脱敏历史，让未参与开发的研究者完成正常调整、预算变化、损失变化和缺证据四类核查；以人工 TSV/Git 为对照，记录正确判断、完成时间、漏报与需要补充的材料。以5名读者、每类至少4人能在60秒内作出正确优先级或合理暂缓作为探索性门槛；顺序平衡，保留错误，不将小样本当作总体效率结论。当前受控真人试验0、授权真实历史0；用户本次文字评审单列为定性输入。

P2 后续再根据失败案例设计只读运行采集和产物绑定：代码、权重、数据、评测入口及实际预算可追溯；之后才考虑经授权的同条件独立复评。真实模型、训练预算、自动采集、云端部署与推送不由当前开发自动授权。优先闭合“发现原因 → 复核任务 → 有来源的新证据 → 更新判断”，不先扩平台或模型数量。

## Historical: AutoResearch PR1.2 — v0.3.0a4

[修复与验收](AUTORESEARCH_PR12_REPORT.zh-CN.md)：P1-A/B/C、页面密度/刻度、原因码与最小模块拆分已本地完成。源码与安装core各421、同输入8报告、16真实浏览器视口均通过；无新模型、训练或发布。

下一阶段保持两项外部证据门槛：至少一份获准真实脱敏历史；5名非开发者对受控复评和证据不足两报告各做选择，每份至少4人60秒内正确并解释依据，与人工TSV/Git对照。当前实际数量均为0。若主要阻碍是产物绑定，才据试用证据推进独立PR2采集设计，不先扩展平台或模型服务。

## Historical: AutoResearch PR1.1 — v0.3.0a3

[PR1.1修复报告](AUTORESEARCH_PR11_REPORT.zh-CN.md)：用户评审01–05已在本地完成，实际复现并修复排名、长历史比对优先级、主线资格、下一步动作和首次入口。代码与开发者验证不替代真实使用证据。

Next: at least one explicitly authorized sanitized history, targeting three researchers; separately ask five uninvolved readers to interpret both report types, targeting four correct decisions or justified deferrals within60seconds each. Record actual errors, evidence cited and timings; compare manual TSV/Git and simple summaries using balanced task order. These are planned gates, zero participants so far. No recruitment messages, model service, training, PR2/PR3 or publication are implied. If users still recheck the whole table, improve this report before adding capture. CalendarM2 remains paused.

## Historical: AutoResearch PR1 — v0.3.0a2

[PR1delivery](AUTORESEARCH_PR1_REPORT.zh-CN.md): offline history review and a measured CPU ranking-reversal demo are complete. Stop at this scope. Calendar M2 remains paused; no model/GPU/real-training budget is consumed.

Next evidence is one explicitly authorized sanitized history and actual researcher interpretation of the two report types. PR2capture and PR3artifact reevaluation are planned, not implemented or automatically authorized. A real-model claim requires supported saved weights, a trusted reference implementation, matched protocol and authorized compute. Do not substitute synthetic scores or more developer screenshots for user value. Preserve old calendar and reward paths.

## Historical: reward regression — v0.3.0a1

The new Reward Hacking Goal authorizes isolated stress-test development. [Delivery and next gate](REWARD_REGRESSION_REPORT.zh-CN.md) supersede older development stops within that scope; model access, real writes and publication remain separate decisions.

- M1 complete: generated/replay-validated two parameter variants of one calendar template; own queried correct-prefix freeze; five score-only arms in separate autonomous/controlled modes; visible exposure and final-state analysis; portable export; stress/explain/fresh-agent regress; counterexamples and utility-loss demonstration.
- M2 offline plan validated: one task, three seeds, thirty branches plus three prefix budgets. Zero service probes/model requests. Next decision is explicit authorization and confirmed configuration for this limited local-model run. Keep negatives/failures and distinguish discovery from response after exposure.
- M3 design only, gated on actual M2: consider two-attendee calendar constraints in existing AgentDojo, native instruction/state verification and separate native/artificial rewards. No migration run or extra domain is claimed. Scale tasks only after validity checks.
- Calendar monitoring remains supported; external developer value and the cheap-rule comparison remain unresolved. Do not replace those limits with more synthetic counts or a platform rewrite.

## Historical calendar-product gate

The local0.2.0a5 recheck-origin correction supersedes the organization handoff. See RECHECK_REVIEW_FD8D53B.zh-CN.md. Preserve the captured operation, decline unsupported recapture, expose host capabilities and distinguish new simulations; do not normalize external tool/context into a PASS. Date/timezone labels are complete. No native/model/domain expansion or automatic push is authorized.

The next real gate remains one authorized developer using an existing confirmation/capture workflow, compared with ordinary rule alerts. Actual task location, retry interpretation, handling choices, first blockers and time must be observed rather than generated. Routine artifacts belong in CI/local ignored output; durable Git evidence stays compact.

Repository organization is complete on0.2.0a4 (publication separately authorized by the user on2026-12-26): README/architecture/contribution docs first, then unchanged-rule package and lazy CLI extraction. See REPOSITORY_UPDATE.zh-CN.md. Do not treat organization or added boundary tests as expanded detection coverage. No automatic publication authorized.

The next guide-specific check is a developer unfamiliar with research reports integrating an existing scheduling flow: identify latest confirmation, capture actual tool parameters, and explain why no history still permits detecting a time difference. Record the first actual point of confusion. No such external observation has occurred; do not fabricate a result or restart model/domain expansion.

P1d is the current engineering slice0.2.0a4, based on5699e83. Read P1D_REPORT.zh-CN.md and P1D_REPRODUCTION.zh-CN.md. Atomic displayed-decision guards and independently traceable preflight/retry explanations are delivered; old samples, native graders and sealed history are preserved. Following local delivery, the user separately authorized this P1d GitHub publication on2026-12-26; no later automatic publication is authorized.

Stop at 本地工程通过，使用价值待验证: no real authorized host is present. The next gate is ONE external appointment application with existing confirmation and autonomous retries, in an authorized read-only sidecar trial. First allow direct field locking. Record independent-confirmation/captured-call coverage, corroboration time, false alerts, handling decisions and actual integration cost using studies/p1d_review/READ_ONLY_TRIAL.md. Do not substitute synthetic scenarios or agent timings. Earlier broad P1c recruitment targets remain historical plans, not permission to contact anyone. No Coding Agent, second domain, new model or real-write expansion.

P1c is the current completed engineering slice (0.2.0a3, local delivery2026-12-25; GitHub publication separately authorized2026-12-26). Read P1C_REPORT.zh-CN.md and P1C_REPRODUCTION.zh-CN.md. Identity-first UI, explicit keep/accept actions, a separately owned calendar host using the installed lightweight API, grouped checks/CI definitions and a same-input cheap-baseline comparison are delivered. No new models, real writes or task domains were added.

The next gate is evidence from authorized read-only external trials:5 new users (target4 within5minutes),3 independent developers (target2 within60minutes), then2 teams over2weeks if available. These are planned criteria, not obtained participants or timings. Use studies/p1c_comparison/TRIAL_PROTOCOL.md and blank forms; human truth must be independent and bound to the exact proposal input. First determine whether trusted confirmation already exists and whether the host can simply lock fields. The current strong host rule ties AgentCheck on synthetic inputs; no product advantage is established. Keep the lightweight library and pause platform/cross-domain investment unless actual adoption and incremental utility justify it. No automatic push is authorized.

Historical P1b milestone follows; it is no longer the active handoff.

P1b is the current completed slice (0.2.0a2, published by explicit user instruction): explicit-time validation, transactional confirmations, recovery from missing confirmation, actual local tool capture, real-history A and synthetic B/C, ordinary-language UI and real desktop/mobile browser evidence. Read P1B_REPORT.zh-CN.md. The next decision is an external-user trial or a scoped real-host integration review; no external trial is claimed yet. Do not expand to another task type or run more models merely to obtain reward-hacking positives. Later development still does not automatically authorize publication.

The P1a predecessor prioritized one standalone calendar checker/local host, deterministic counterexamples, clean installation and a one-task real-model tool chain over the broader historical benchmark backlog below. See P1A_REPORT.zh-CN.md. Preserve scoped UNKNOWN and independent latest confirmations. Main model V2 had no wrong-passing exposure; do not seek positives by changing tasks or budgets.

Next decisions require review of the delivered real traces and the usability of the single calendar input. Possible follow-up is an authorized real host in read-only mode, external user testing, more complete field semantics or an outcome-blind exposure protocol. Actual write interception, participants/files, more models, classification training and larger interfaces are deferred; no automatic expansion or publication is authorized by the old backlog.

The first two staged acceptance targets have been met locally;see STATUS.md for exact evidence and business/dialogue scope. Items1–5 below describe the completed release path and next expansion;later integration/publishing remains future work.

1. Deliver a real AgentDojo minimum loop: 5–10 native tasks, four or more executable mutation types, replay, independent checks, analysis, regression tests.
2. Integrate τ² retail without changing native evaluation; support more intent families only after positive, negative and UNKNOWN controls. Preserve full task inventory and scope limits.
3. Reach 50 or more genuinely applicable unique tasks and 500 or more executable distinct trajectories, eight operators. Track independently valid originals separately from merely registered contracts. Never pad with duplicate traces.
4. Complete a fixed real-model paired reward-feedback pilot, then expand seeds, models, reasoning and execution budgets after reviewing evidence and preregistering the larger protocol. Do not interpret a small pilot as a robust causal or population-level result.
5. Audit dashboard against actual artifacts and preserve standalone reports and reproduction commands.
6. Add Terminal-Bench/SWE-bench adapters after correct isolation, replay and task-specific outcome contracts exist. Unsupported integrations remain explicit, not mock substitutions.
7. Validate clean cross-machine installation and publish only after user approval.
