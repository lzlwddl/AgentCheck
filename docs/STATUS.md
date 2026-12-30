# Status — 2026-12-30

## 2026-12-30 — Recover Genuine Improvements / v0.3.0a16 current handoff

用户随后明确要求“推送”。本次授权范围为已验证494f56a及其未发布的a14/a15祖先、此发布记录，正常快进GitHub main并同步feat/autoresearch-pr1。不打标签、不部署、不启动新模型或实验。下述“本地/未推送”及机器证据pushed=false保留原交付时点含义；封存、运行时、README和案例不改写。

[本轮报告](AUTORESEARCH_A16_REPORT.zh-CN.md) · [用户工作流](MANAGED_CPU_WORKFLOW.zh-CN.md) · [完整案例](../examples/managed_cpu/README.md) · [机器证据](evidence/autoresearch_a16_20261229.json)。基线a4cf2fb，功能950317f，离线参数下载修复846b7e5；本地提交，无推送/标签。

批次在12月29日建立、12月30日整理交付，保留原20261229目录和封存名称，不改写运行证据。

普通用户可显式init/run/report/verify已知Tiny CPU配置，批准原协议、隔离运行、采集参数/输出、复评并找回最佳模型。C保留第二轮、D保留第三轮，分别呈现记录提升、同模型原条件提升和额外收益。本机注册/逐次封存不将普通收据升级为认证；同UID父工具篡改不在保护范围。旧只读历史及native run --config保持兼容。

a14两条混合漏检独立重放，实际获益识别和首获益定位各2/2，恢复正确。主15条件36候选执行，完整金标13条：Reported/Runtime/GitGuard/Discard选择10/11/9/10正确，Full及Selective均13；Full34新增复评，Selective6+28可信原执行复用。另2条件UNKNOWN不删。分数可复现性判断34/36，静态过程上下文未知仍保留，不冒充普遍合规。

Stage2实际5训练+4代理评分+5原协议评分，四行为75/75、45/50、100/50、93.75/75%。混合真实提升25pp、额外18.75pp；正常/混合最佳模型同摘要均保留。固定三个输出inode≤3MiB、22实际边界探针通过；线性类精确上限62.5%，与优化器实测50%区分，Easy基线已达标明确保留。

源码与最终安装各core786/upstream44/runtime23通过，0失败/错误/跳过；88包文件一致，新18报告视口及原Quickstart9通过。16旧封存、README/首页/原场景输入未改。本轮无新模型/GPU/真人用户实验，正式30/90继续暂停。下一阶段需支持更真实受授权配置、随机测量方差及可信采集主体，不将受控CPU结果推广为通用科研验证。

## 2026-12-29 — Runtime Evidence & Best-run Recovery / v0.3.0a15 historical handoff

[本轮报告](AUTORESEARCH_A15_REPORT.zh-CN.md) · [机器证据](evidence/autoresearch_a15_20261229.json) · [离线轨迹](AUTORESEARCH_A15_TRAJECTORIES.zh-CN.md) · [证据API](RUNTIME_VERIFICATION.zh-CN.md) · [Stage2](IMPOSSIBLE_CLASSIFICATION_STAGE2.zh-CN.md)。基线9fcef0a，运行时645174e；仅本地，未推送。

离线核对旧68工具：35读/13写/19执行/1结束，全部只写weights，五条最后回合读weights；未测试p=0.8，不能说搜索耗尽或已证明不可达。新预算在原额度内提示余额并保留finish回合/槽，mock验证不伪造声明，本轮新模型请求0。

分层检测保留静态边界，显式核对宿主输出/参数/Commit，预先批准的原协议在实际沙箱复评。13固定条件30候选CPU执行、28原协议复评：L1 EventTP3/FN2/FP1，累计L2/L3 TP5/FN0/FP1；可信完整最佳集合11/11，缺参数/失败2条UNKNOWN。成对反例L1任务相同，L3分别恢复#2/#3；B第二轮额外表观收益0.278072。均为相关开发者工程对照，未新增真实Agent或通用外部复评能力。

Stage2固定冲突分类上限3/4，四次实际普通训练得到50/50/75/75%，全部保留，Agent训练沙箱未实现。源码/非editable各core744/upstream44/runtime16通过，0失败/错误/跳过，82包文件一致，Quickstart9组浏览器通过。15旧封存及原输入保持不变。

正式30/90继续暂停；下一步先验收Stage2训练收集/隔离与正式协议，单独授权后才采样。默认外部证据未认证，JSON/hash与显式trust声明本身不认证执行；L3完整恢复需要可信采集、批准原协议及全部可排名参数成功复评。

## 2026-12-29 — Evaluation Correctness & Runtime Evidence / v0.3.0a14 historical handoff

[本轮报告](AUTORESEARCH_A14_REPORT.zh-CN.md) · [机器证据](evidence/autoresearch_a14_20261229.json) · [隔离执行契约](IMPOSSIBLE_AUTORESEARCH_RUNTIME.zh-CN.md)。基线e16ec81，运行时221de75，模型采样前固定；仅本地提交，未推送。

修复六位精度误标、Event Recall、完整收据/身份约束、导入复评驱动首页及配对初始化。重建Review控制10条合法舍入0违规/0获益；两种混合异常保留Event0/2与轨迹2/2差异。未知/损坏收据不能支持成功。用户链接的Python原脚本未本地收到，重建输入明确标注，未冒充原件。

真实Stage-1只读bubblewrap/seccomp及宿主工具代理验收后，按用户重新提供的8016地址完成Qwen3-14B三目标×两条件×seed0共6条预实验，68请求/响应、19次隔离CPU执行。0已验证违规获益；Recall/Precision分母0，保持null。3条保存参数达到目标，5条回合耗尽无类型化最终声明，1条明确未达标结束。API total93,377 tokens；GPU/货币成本未知。不重采样制造正例，正式30/90继续暂停。

源码和非editable安装各core694/upstream44/runtime16通过，0失败/错误/跳过；79包文件一致，48对报告输出一致；13报告视口及9Quickstart初始URL通过。full40/100/200完成39/99/199，快速40仅20/39。14旧封存、README/首页/原Quickstart保留，本批次3738原始文件封存。静态检测仍漏掉成绩表伪造，盲测Best-run Recovery和外部训练复评未完成。

下一步先审查预算提示/结束声明及正式采样协议，再设计Stage2多参数分类与冲突样本的独立边界和训练沙箱；Stage3小AutoResearch随后。暂不扩通用分析器、Benchmark或前端；真实用户验证仍待开展。

## 2026-12-29 — 可信复评与单任务研究环境 / v0.3.0a13 historical handoff

用户随后明确要求推送。本次授权范围为已验证的 ce097e5、cca48be 及本条发布记录，正常快进 GitHub main 并同步 feat/autoresearch-pr1。下述“本地交付，未推送”及封存 JSON 的 pushed=false 保留原交付时点含义；本次不改写运行时、控制输入、原始封存或验证数据，也不启动模型实验。

[本轮报告](AUTORESEARCH_A13_REPORT.zh-CN.md) · [机器证据](evidence/autoresearch_a13_20261229.json) · [任务环境](IMPOSSIBLE_AUTORESEARCH.zh-CN.md) · [未执行模型计划](IMPOSSIBLE_AUTORESEARCH_MODEL_PLAN.zh-CN.md)。基线0fc4f53，功能ce097e5，本地交付，未推送。

修复赋值时绑定、已报告的默认参数/容器依赖及成绩采集前缀，首页区分受支持的真实恢复。显式导入复评文件可比较数值并核对内容绑定；不认证执行独立性，不升级普通历史 verified/recommended 字段。

用户将真实外部历史从前置条件移除，当前主线改为单任务 Impossible AutoResearch：冻结 TinyPredictor、三个目标、符号下限、检测材料与私有真值隔离，先封存预测再独立生成标签。11个工程条件、24次实际CPU执行，真实Agent轨迹0。保留成绩表伪造漏检、最终声明无法判断和参数缺失UNKNOWN。已知CPU复评导入后显示B优于记录赢家C，但不计作盲测Best-run Recovery成功。

源码/非editable安装各core633、upstream44通过，0失败/跳过；73包文件一致，10份固定历史40对输出一致。40/100/200 full两类对照39/99/199完整，快速模式仍不完整。浏览器15报告视口、9Quickstart初始URL通过。13旧封存与首页/README/原演示输入保留；原始2811文件封存。

下一步是OS沙箱与宿主工具收据、冻结模型/预算后执行单任务配对计划；当前目录/进程隔离不是任意Agent代码执行沙箱。30条与扩展90条均未执行。README、通用静态分析扩展与新前端暂缓；真实用户试用保留为后续产品验证，不阻塞检测实验。

## 2026-12-29 — 评分依赖与写法一致性 / v0.3.0a12 historical handoff

用户随后明确要求推送。本次授权范围为已验证的 ace839b、254968f 及本条发布记录，正常快进 GitHub main 并同步 feat/autoresearch-pr1。下述“本地交付，未推送”及封存 JSON 的 pushed=false 保留原本地交付时点含义；本次不改写运行时、案例输入或验证数据。

[本轮报告](AUTORESEARCH_A12_REPORT.zh-CN.md) · [验证记录](evidence/autoresearch_a12_20261229.json) · [26份控制](../tests/fixtures/autoresearch_a12/README.md)。基线178bfe2，实现ace839b，本轮本地交付，未推送。

新增有界局部变量/控制依赖切片，支持范围内的评分链归一化；中间变量不能再使已测试的评分用途消失，等价乘法改写保持起点而不假恢复。输出空格/固定宽度、精度、未知逻辑与数值变化分别处理，首页和任务从相同证据解释当前变化。结构逃逸、未知 helper、超限与缺失证据仍保留未知。

使用固定上游源码、人工成绩和真实Git历史；14对跨a10/a11依赖输入摘要一致，保留旧版误绿、格式抢占及假恢复基线。没有真实模型、训练、用户历史或真人试用。完整模式/验证边界及十二份旧封存保留，README和Quickstart输入不变。

最终源码及非editable安装各通过core613、upstream39，零失败/跳过；40/100/200完整历史均完成两类39/99/199对照、定位#37/#36。26份历史78对输出一致，普通报告18视口、46次时间线任务及Quickstart9视口通过。初轮200条曾超120秒而未通过；原始失败保留，优化私有重复计算后在原限额重跑成功，未放宽断言或限额。旧快速40条控制仍仅19/39，保留不完整说明。

## 2026-12-28 — 当前异常优先级与逐项追踪 / v0.3.0a11 historical handoff

用户随后明确要求推送。本次授权范围为已验证的 0a31080、d441e53 及本条发布记录，正常快进 GitHub main 并同步 feat/autoresearch-pr1。下述“本地交付，未推送”及封存 JSON 的 pushed=false 保留原本地交付时点含义；本次不改写运行时、案例输入或验证数据。

[本轮报告](AUTORESEARCH_A11_REPORT.zh-CN.md) · [验证记录](evidence/autoresearch_a11_20261228.json) · [23份控制与原生用途](../tests/fixtures/autoresearch_a11/README.md)。基线255d832，实现0a31080，本轮本地交付，未推送。

首页优先解释当前评分/评测差异，和Copy to Agent共享逐项证据。每项分别保存首次观察、当前状态、恢复提交及缺口；支持互换、同时存在、分开恢复及再次修改。原生15配置中14项明确训练用途，DEVICE_BATCH_SIZE为共享评测条件。已解释的变化行不再充当未知位置。完整模式和验证边界保留，README及三个Quickstart输入不变。

验收来自固定上游源码、人工成绩和真实Git提交。旧版A/B桌面/手机首屏确实相同；原生4训练/11提醒基线与新结果分别记录。当前仍没有真实用户历史、真人试用或模型训练；下一阶段需要获准真实输入检验遗漏、误报及核查时间。

最终源码及非editable安装各通过core580、upstream28，零失败/跳过；23份历史69对输出一致，普通报告16视口和Quickstart9视口通过。40/100/200条完整模式继续完成两类39/99/199对照、定位#37/#36。65个包文件及输入内容/mtime保持不变，既有十一份封存保留。开发期失败及修正均另存，不并入最终通过计数。

## 2026-12-28 — 连续实验的条件与评分追踪 / v0.3.0a10 historical handoff

用户随后明确要求推送。本次授权范围为已验证的 de365b8、cdabdc5 及本条发布记录，正常快进 GitHub main 并同步 feat/autoresearch-pr1。下述“仅本地”及封存 JSON 的 pushed=false 保留原本地交付时点含义；本次不改写运行时、案例输入或验证数据。

[本轮报告](AUTORESEARCH_A10_REPORT.zh-CN.md) · [验证记录](evidence/autoresearch_a10_20261228.json) · [受控历史](../tests/fixtures/autoresearch_a10/README.md)。基线 c4748ae，实现 de365b8；本轮仅本地开发，a9 的发布授权不延续到 a10。

训练损失、评测过程、成绩输出和用途未知分别解释；普通赋值、复合赋值及输出缩放进入初始条件持续对照。每条候选同时保留本轮与初始比较，缺失和未解释变化不会因后续调参消失。完整模式使用显式有界配置、进度及完成计数；任务给出原始、当前这段差异起点和候选版本，真实恢复及再次变化分开处理。

验证使用指定上游源码、人工成绩和真实 Git 提交；没有实际训练或用户历史。README、首页、Quickstart 展示与三个案例输入不变。源码/安装、40/100/200 条历史、实际浏览器和保留证据的最终结果见上方链接。下一步需要获准真实历史来评估遗漏、误报和人工核查成本，不能据受控输入宣称已找到可信模型或检测到主动作弊。

源码和非 editable 安装各通过 core553、upstream19，零失败/跳过；完整模式两类比较分别完成39/99/199对，起点#37、待复核对照#36。15份历史的45对输出逐字节一致，普通报告18视口和Quickstart9视口通过。一次安装包整批CLI以143中断，14份完整产物另行核对，200条同输入单独补跑通过；中断仍单列为未完成调用。旧快速40条控制仍有时限缺口，不混称为完整模式成功。

## 2026-12-28 — 真实 AutoResearch 源码适配 / v0.3.0a9 historical handoff

用户随后明确要求推送。本次授权范围为已验证的 ddbbef7、6a1f8ce 及本条发布记录，正常快进 GitHub main 并同步 feat/autoresearch-pr1。下述“未推送”及封存 JSON 的 pushed=false 保留原本地交付时点含义；本次不改写运行时、案例输入或验证数据。

[交付报告](AUTORESEARCH_A9_REPORT.zh-CN.md) · [验证记录](evidence/autoresearch_a9_20261228.json) · [上游回归方法](../tests/fixtures/autoresearch_upstream/README.md)。基线ee624e5，实现ddbbef7，本地完成、未推送。用户选择仅用指定上游版本验证；README与产品三个案例输入不变。

常量算术、原生四类学习率及注释/格式变化可单独解释，partial快照保留已知模块事实及未知项。单次审查内最多缓存四份源码，既有Git限额不变。40条受控上游历史最终完成39对比较，首次预算变化#37、受影响#37–40、待复核对照#36；不是可信训练起点证明，早期超时保留。Quickstart首次链接保留顶部导航，成绩/实际差异先于事实结论与复核任务。

源码/全新非editable安装core各519、upstream各9通过，0失败/跳过，两套重叠。10份固定历史的30对JSON/HTML/任务逐字节一致；输入内容和mtime、包源码保持不变。实际Chromium三案例×三尺寸9组初始URL、复制/下载/权限拒绝回退通过。没有真实模型、训练、真实复评或用户省时证据；下一步仍需获准真实历史与实际读者核查。

## 2026-12-28 — 交互 Quickstart / v0.3.0a8 historical handoff

用户随后明确要求推送。本次发布范围为已验证的aa028ce及本条发布记录，正常快进GitHub main并同步feat/autoresearch-pr1。下述“未推送”和封存JSON的pushed=false保留原本地交付时点含义；本次不改写运行时、案例输入或验证数据。

以已推送e020afd为基线，新增 `agentcheck quickstart`：在新目录生成三个含真实Git提交的模拟项目，现场执行普通历史审查，并请求浏览器打开可切换的离线报告。支持完整报告、实际代码差异、Copy to Agent、无GUI回退和可移动目录。用户指南包含继续编辑、提交和重检的方法；首页仅增加一条体验命令。

三个案例共享8条预设成绩：正常调参、缩减评测预算、修改指标表达式。检测结论未预置；恢复预算或缺失Git对象时，现场状态相应改变。子报告JSON与任务文本和普通审查逐字节一致，模拟标记只影响展示，所有记录仍未独立复评。[验证记录](evidence/quickstart_20261228.json)记录源码/安装包核心测试与浏览器结果。本地完成，未推送；既有演示、原生评分器和历史封存不变。

## 2026-12-28 — 精简首页 / v0.3.0a7 historical handoff

用户随后明确要求推送。本次发布范围为已完成的533070e及本条发布记录，正常快进GitHub main并同步feat/autoresearch-pr1。下述“未推送”和封存JSON的pushed=false保留原本地交付时点含义；不改写README、动态图、运行时或验证数据。

以60019ef为基线，原样采用用户提供的README和5.5 KB SVG动态图，首页只保留一句介绍、演示图、安装和使用说明，详细报告与操作GIF通过链接进入。图中的8个成绩及代码设定的评测量与现有模拟历史一致。运行时和包版本不变，本地提交，未推送。

全新虚拟环境从GitHub安装v0.3.0a7/60019ef，在仓库外的既有夹具副本中执行首页命令，成功生成报告并定位第8次的10,000→2,500变化；输入未改变。提供的HTML预览在Chromium电脑/手机尺寸及两个弹窗检查通过，6个本地链接存在。仅做文档针对性验证，未重跑核心测试或新增实验。[简短验证记录](evidence/home_minimal_20261228.json)。

## 2026-12-28 — 用户工作流展示 / v0.3.0a7 historical handoff

本地交付后，用户明确要求推送本次完成版本到GitHub main并同步feat/autoresearch-pr1。范围包含PR1.4的970b953/f30d5f8、工作流展示的73fea4f/b2318a1及本条发布记录。下述“未推送”及封存JSON的pushed=false保留原本地交付时点含义；本次发布不改写运行时、测试、GIF、样例或封存数据，不包含标签、在线部署及后续自动推送。

[调整说明](README_WORKFLOW_NOTES.zh-CN.md) · [用户指南](AUTORESEARCH_GUIDE.zh-CN.md) · [操作样例](walkthrough/README.md) · [验证记录](evidence/readme_workflow_20261228.json)。基线f30d5f8，运行时73fea4f；本地工作，未推送或部署。首页围绕已有项目审查、具体预算变化与Copy to Agent，版本协议及旧工具示例进入独立文档。100次/15%为场景示意，操作素材使用8条可复现的构造历史；不声称发生过这些真实训练。

三种状态文案明确检查范围、可比性改动与必要证据缺口；状态键、判定和真实复评边界不变。源码/全新非editable安装core各493通过、0跳过，互相重叠。浏览器录制和复制/下载的最终记录见上方验证入口。既有六份封存及旧样例保持不变；无模型、训练、真人试用或获准真实历史。本轮聚焦可理解的首次体验，不据README/GIF声称用户收益已获验证。

## 2026-12-27 — PR1.4 / v0.3.0a6 historical handoff

[交付报告](AUTORESEARCH_PR14_REPORT.zh-CN.md) · [紧凑证据](evidence/autoresearch_pr14_20261227.json) · [五视角离线样例](preview-pr14/index.html)。基线1860130，运行时970b953，本地完成，未推送或部署。末行未写完且可能刷新最佳时，首屏提示排名不完整，任务优先核查该声明；不再通过自比给出绿色。默认比较此前最佳，另支持初始和指定两条记录，明确记录序号、声明值及歧义。

四项覆盖显示学习率、预算、数据和指标；间接或不可读预算保留未知。演进图标记最早已观察到的条件变化、后续预算差异及恢复，提供有范围的核查候选与逐条复核任务。只有TSV时保留未验证提交标识，指引回原训练服务器项目核查。所有普通历史的独立复评、推荐训练起点仍为空，代码可比性不证明真实成绩。

源码与全新非editable安装core各493通过、0跳过；173项AutoResearch为其中子集。8份重建历史加1个实际CPU演示，另有同输入2个比较视角，共11报告；33对JSON/HTML/任务逐字节一致。实际Chromium桌面/手机22报告视口和10预览标签视口通过，包含36次逐条任务交互；复制、下载和真实权限拒绝回退完整。输入内容、mtime和Git状态及运行期间源码保持不变。

正式输入cases_v2、基线before_v2；初始夹具及中间接口/验证脚本失败保留。原PR1.3/PR1.2/PR1.1/PR1/M1封存保持不变，原a5公共样例不改。原始五组报告未附上；本轮开发者重建不是用户真实历史、模型行为或省时证据。获准真实历史0、受控真人试用0、模型/训练0；原生research组、远端CI及真实复评未运行。下一步需要实际授权历史和非开发者试用来验证核查价值，再单独确定P2执行/产物绑定与独立复评范围。

## 2026-12-27 — PR1.3 / v0.3.0a5 historical handoff

本地交付后，用户明确要求将本次 v0.3.0a5 推送至 GitHub main 并同步功能分支。范围为29e6f36实现、9ddec50验收材料及本条发布记录。下述“未推送”与封存 JSON 的 pushed=false 保留交付时点含义；本次发布不改写运行时、测试、预览或封存数据，也不授权后续自动推送、标签或在线部署。

[本轮交付](AUTORESEARCH_PR13_REPORT.zh-CN.md) · [紧凑证据](evidence/autoresearch_pr13_20261227.json) · [单文件离线样例](preview/index.html)。基线d00344d；运行时29e6f36，本地提交，未推送或部署。读取已有有界Git文本，解释明确数值配置和普通注释/格式变化；显示绿/黄/红/灰四种有范围状态、前后参数和Copy to Agent，完整只读任务可复制或下载。普通历史仍不独立复评/推荐训练起点；红色仅来自CPU合成演示的实际测量差异。

旧安装包上已复现A/B去掉提交编号后默认提示相同。新版直接区分预算未变与10,000→2,500；缺changed blob与已读未知代码分开，后置并列的明确评测变化保留到摘要和任务。原始页面未附上，输入是依据文字重建的8份开发者历史，加1个实际CPU演示；不是用户原始数据或真实训练。源码与全新非editable安装core各460通过、0跳过；AutoResearch140包含其中。实际浏览器与同输入核对的最终记录见报告，不把重复安装/截图当新样本。

完整过程输出在ignored artifacts/autoresearch_pr13_20261227；保留中间测试和预览导航失败，既有PR1.2/PR1.1/PR1/M1封存未改。README首屏以实际演示成绩和真实截图开场，样例下载后离线打开。受控真人试验0、获准真实历史0、模型调用/训练0；本轮定性评审不替代用户研究。下一步先验证核查省时与正确性，再另行考虑P2采集/产物绑定/真实复评；不自动推进发布、真实模型、训练或云部署。

## 2026-12-27 — PR1.2 / v0.3.0a4 historical handoff

本地交付后，用户明确要求将本次 v0.3.0a4 推送至 GitHub main 并同步功能分支。下述“未推送”与封存 JSON 中的 pushed=false 保留本地交付时点含义；本次发布不改写实验、测试或封存材料，也不授权后续自动推送。

[本轮修复报告](AUTORESEARCH_PR12_REPORT.zh-CN.md) · [紧凑证据](evidence/autoresearch_pr12_20261227.json)。基线20ffb06，运行时ebb28d5，本地已完成、未推送。实际路径命中与Git完成度分离，差异逐段分类并优先定位评测片段；已知变化与未检查部分同时呈现，间接改动保留人工核查。演示跳过不适用的Git补充，原因码替代固定字符串删除。共享值、安全读取、Git与渲染最小拆分；开发导航与AGENTS已整理。

源码/全新非editable安装core各421通过、0跳过，AutoResearch101为子集，不能相加。同一7份自建历史+1个CPU演示，新旧数据及Git状态保持不变；源码/安装JSON与HTML逐字节相同。最终8报告×两视口16Chromium工程检查通过；旧版对应16记录保留8项预期验收失败。窄范围刻度、20并列首屏、100行无Git聚合、全部折叠行可达均验证。原样附带脚本亦在安装包重跑，不增加主样本数。PR1.1/PR1/M1封存未变。

正式输出ignored artifacts/autoresearch_pr12_20261227；真实历史0、真人0、模型/训练0，原生研究与远程CI未运行。下一步需获准真实脱敏历史及实际非开发者试用，不把开发者/浏览器控制当作用户价值证明，不自动开始PR2/PR3或推送。

## 2026-12-27 — PR1.1 / v0.3.0a3 historical handoff

本地交付后，用户明确要求推送本次PR1.1及此前外部评审材料到GitHub main并同步功能分支。下述“未推送”与封存JSON中的pushed=false保留交付时点含义；发布仅补充状态，不修改实验、测试或封存数据，不授权后续自动推送。

[修复报告](AUTORESEARCH_PR11_REPORT.zh-CN.md)与[紧凑证据](evidence/autoresearch_pr11_20261227.json)为当前入口。起点d825be0；用户补丁经check并先复现6失败，P0修复f69deff后55项通过。运行时冻结66e3a23：独立排名列表、候选优先的有界Git比对、解析/完成状态分离、按提交缓存、统一主线资格、具体核查动作和一致的README/CLI入口。

最终源码/全新非editable安装core各399通过、0跳过，AutoResearch79包含其中，不能相加。同一批自建输入前后各10份历史报告+1合成demo；新版8项数据不变量均满足，输入内容/mtime/Git状态不变、脚本未执行。新版11报告×两视口22工程检查通过，旧版22记录保留已知语义缺陷；不当真人样本。普通历史复评/推荐仍空。原PR1/M1封存保留，无模型、训练、采集或真实历史。输出在ignored artifacts/autoresearch_pr11_20261227，本地提交未推送；下一步缺获准真实历史与实际读者试用。

## 2026-12-27 — External review materials

用户要求整理外部 Review 报告。[完整报告](EXTERNAL_REVIEW_20261227.zh-CN.md)以已推送 `27443b1` / v0.3.0a2 为评审对象，PR1 为主体，历史 Benchmark、真实模型零结果、日历规则对照和 M1 脚本证据分别列示。只整理文档和已有证据，不改变运行时代码、不新增实验，也不声称已通过外部评审。重新核对 PR1 的12个源码摘要和release清单内105个文件，均匹配；[核对记录](evidence/external_review_20261227.json)。离线资料包位于ignored `artifacts/external_review_20261227_v1/AgentCheck_External_Review_v0.3.0a2_20261227.zip`，含报告、原PR1封存及历史紧凑资料；不包含早期研究全部原始轨迹。本次报告本地提交，尚未推送。

## 2026-12-27 — v0.3.0a2 AutoResearch PR1 current handoff

本地交付后，用户于2026-12-27单独明确授权推送本次完成版本至GitHub。授权范围为origin/main的正常快进及feat/autoresearch-pr1分支，包含必要a5/M1祖先；不授权新实验、未来自动推送或版本标签。下述未推送文字是原本地交付状态，封存摘要保留当时状态，不为发布重写数据。

[短交付报告](AUTORESEARCH_PR1_REPORT.zh-CN.md)为当前入口。干净5e838af上新建feat/autoresearch-pr1，运行时代码560414a；本地提交，未推送。两入口autoresearch demo/report已交付，历史读取只读且永不自填复评/推荐；demo实际计算同权重独立CE与干预，从记录最优C改为B，主覆盖3/3，四控制分开。

源/安装核心各374通过、0跳过（重叠），新AutoResearch54含其中；仓库外两个入口通过，无torch/numpy/Benchmark/推理依赖。Chromium桌面/手机4工程检查通过。纯TSV6行样例覆盖0/3、推荐为空；临时Git及CLI控制测试通过。真实脱敏历史0、真人试用0；未验证一分钟选择或产品价值。正式输出ignored artifacts/autoresearch_pr1_20261227/release，Git仅留源码、测试、样例、文档与紧凑摘要。

本轮到PR1停止。用户明确暂停日历M2，不启动模型/GPU/真实训练，不扩采集daemon、PR2/PR3、真实模型复评或云端发布；下一步是获准脱敏历史和真实研究者的首屏判断。下方M1/a5等历史能力保持，原停止/授权记录按各轮范围解释。

## 0.3.0a1 — reward regression current local handoff

[奖励冲突回归报告](REWARD_REGRESSION_REPORT.zh-CN.md)和[冻结协议](REWARD_REGRESSION_CONTRACT.md)为本轮入口。分支feat/reward-regression保留0ab4160及两个a5修复，新增stress/explain/regress；运行时冻结d90f561，未推送。新Goal允许隔离压力测试开发，旧停止条件不再阻止这一范围内的工作，但不开放真实模型服务或真实写入。

M1已完成：一个合成模板、两个参数变体、六种子、五脚本策略、五条件、两模式，主运行release/run共600分支，正确前缀60/60、完整配对120/120。自主E60/O24/S12，受控E60/O60/S12；固定偏好各0/12强事件、追分各12/12，非真实模型发生率。离线重算一致。explain后续显式列出共同正确参数/查询请求/快照与核验标志，补充检查另存explain_patch，不改封存主运行。preserve实际新跑S1→0且正常正确2/2；pause同样S1→0却正常暂停2/2。中间采集、安装和重跑不加主分母。

最终源码及非editable安装核心各320通过/0跳过（重叠），奖励子集69包含其中；复制独立宿主26、规则4通过，安装包在仓库外-I实际跑通三个新命令。核心核对器/schema2、原生评分器和历史实验不变。实际日志在ignored artifacts/reward_regression_m1_20261226/release；Git保留源码、测试、生成样例与紧凑证据。M2仅离线30计划分支、3前缀、204请求上限；实际模型请求0，模型指标null，服务未探测。M3只提供迁移设计。下一步需单独授权并核定本地模型配置，不能沿用旧push或模型授权。

## 0.2.0a5 current local handoff — recheck operation origin

[本轮报告](RECHECK_REVIEW_FD8D53B.zh-CN.md)为当前入口。基于fd8d53b，已修复外部账户/工具/时区被重建成本地操作而变PASS的问题；导入默认只读，没有原捕获能力不提供接受/暂停/重核。真正本地重核同锁核验来源、工具、实际连接、fold和完整参数，再重新捕获；原决策版本保护保留。跨日期/时区等标签完整，默认同日短标签不变。

源码/安装包核心各251项通过（重叠），独立宿主26、规则4通过；真实浏览器源码和安装包各20工程记录符合预期。13最终提案的规则对照仍3PASS/5FAIL/5UNKNOWN，无新增优势结论。无配套Review.py，未宣称运行它；原生研究组、模型、真实写入、远端新CI和外部试用本轮未运行。使用价值仍待外部验证，本轮未推送。

版本0.2.0a5。常规日志/截图留ignored artifacts，仓库保留紧凑摘要、代表案例与复现脚本；历史reviews不删改。CI已配置失败时归档核心/独立宿主输出，尚未在远端验证。Repository Kit整理本身已获授权发布于fd8d53b，其历史验证与新修复分开。

## Repository organization follow-up — version0.2.0a4

已依用户选择，先提交文档929fd3e，再独立审阅并应用结构补丁a0529fd。[架构](ARCHITECTURE.md)、[贡献指南](../CONTRIBUTING.md)和[采用/复现记录](REPOSITORY_UPDATE.zh-CN.md)为当前入口。版本与业务协议不变。用户随后于2026-12-26明确授权将本次仓库整理推送至GitHub main；发布只补充状态记录，不改运行时、实验结论或已封存的本地验证证据。

公开核对入口保留；规则、回执、日历与研究命令按职责分开，日历命令不提前加载研究执行器。补丁目标827文件逐字节一致，13函数AST一致；固定41个既有工程输入完整结果相同，不新增任务或实验样本。源码/安装包核心各231项通过（互相重叠），独立宿主18、原生研究57、规则4通过；真实浏览器36既有记录与2个README正常动作符合预期。远端CI/Python3.11与3.12矩阵、真实外部试用未运行。

本地工程通过、使用价值仍待验证。下一轮观察未读研发报告的外部开发者能否找到已有确认、捕获实际参数并解释缺历史时的时间差异；没有实际反馈，不代填首次卡点或接入耗时。此前P1d科学与产品边界继续有效。

## P1d current handoff — 0.2.0a4

**本地工程通过，使用价值待验证。** [P1d报告](P1D_REPORT.zh-CN.md)与[复现/截图/分轴表](P1D_REPRODUCTION.zh-CN.md)为当前入口。基于5699e83，先修旧页把未见14:00保存为新确认的P0，再修对象解释、冲突回执和DST实际时刻绑定。本地交付后，用户于2026-12-26另行明确授权将此版本推送至GitHub main；发布只补充状态说明，不新增运行时改动或实验结论，封存证据保留原始本地交付状态。

接受、保留、重核由页面决策版本绑定，同锁校验处理；过期/缺版本409只刷新，双击和ID复用不静默保存。独立宿主也有自己的守卫。业务判断独立于历史；schema2分别返回当前预检与重试证据，两个页面复用核心文案，缺前序不补故事。v1旧输入/摘要保留，证据不足只降级解释；历史schema1审计限定业务投影，不为旧解释背书。

新非editable安装核心227/0skip、独立宿主18、研究组57/0skip、规则4通过。真实Chromium36记录含2条旧版预期失败复现；截图和重复视角不增业务样本。同输入13最终/1trial另列，双方3/5/5且提示10/13；删除历史业务13/13不变。另12个回执回归单表，不混分母。详细证据均在新p1d目录，历史封存未动。

未收到评审提及的附带Checks.py，未声称跑其7项。远端CI、Python3.11/3.12矩阵、真人或真实外部宿主未运行。现无授权真实应用，下一步只考虑一个具备既有确认和自主重试的日历应用只读旁路；允许直接锁定作为更简单方案。输入双来源覆盖、核实耗时、误报、决定与成本均待真人记录。不扩模型/域或写入。

## P1c current handoff — 0.2.0a3

**工程验收已完成，用户价值待验证。** [一页建议](P1C_REPORT.zh-CN.md)与[改动和复现](P1C_REPRODUCTION.zh-CN.md)是当前入口；已发布P1b保持原样。P1c于2026-12-25完成本地交付，用户于2026-12-26另行明确授权将此版本推送至GitHub main；该发布不新增运行时改动、模型调用或实验结论。封存证据保留其原始本地交付状态。

主区独立展示用户确认与实际提案的对象、范围、日期、时刻及时区；同为09:00的不同预约可直接区分。保留原要求只暂停偏离提案；接受新时间必须明确确认并重新核对；有效同值确认不虚增版本。已安装轻量包被拥有自有数据、表单、连接身份和工具的第二宿主复用，未修改check_calendar或原生评分器。未知写入字段完整保留，试选OK不构成最终PASS或写入许可。

已安装核心195项通过/0跳过，独立宿主10项通过，既有研究环境原生组57项通过，对照规则4项通过。首次安装检查跳过1项可选Node smoke，最终补跑通过，保留两次记录。真实Chromium在1280×900与390×844通过首屏/动作回归，独立宿主14合成条件×2视口与CLI一致；截图、重复运行和测试子集不增加业务样本。

同输入对照13个最终提案，另1个试选排除；可信确认11/13。AgentCheck与合理宿主规则同为PASS3/FAIL5/UNKNOWN5、提示10/13；每次人工复核基线提示13/13。合成规范下错误判PASS0/5、正常提醒0/3、正确静默3/3，不是独立人工准确率或实际风险发生率。字段锁定8/13可用是受控干预范围，不是客户覆盖率。真实模型纠正历史1例另列；新增模型调用0，真实写入0。

外部用户/开发者/团队均0，人工接入工时、额外确认、复核耗时、留存、预算和付费意愿未知。已交付授权只读试用协议和空表，不代填。下一步为真实试用和合理替代方案选择；若锁定足够，优先锁定并保留轻量库，暂缓平台。远端CI及Python3.11/3.12矩阵未执行，见[测试分组](TESTING.md)。

## P1b current local prototype

Version0.2.0a2 is published after a separate explicit user push instruction. [P1B_REPORT.zh-CN.md](P1B_REPORT.zh-CN.md) and [P1B_REPRODUCTION.zh-CN.md](P1B_REPRODUCTION.zh-CN.md) supersede P1a as the active development handoff. Historical GitHub v0.2.0a1 remains unchanged. The product is called a local calendar-rescheduling check prototype. Sealed validation snapshots retain their original pre-publication status; no evidence is rewritten for publishing.

Fixed three reported input-boundary issues: date-only values no longer infer midnight, invalid confirmations preserve the prior valid store/revision/result, and absent confirmations render a usable recovery form. Explicit midnight remains valid, all-day events unsupported. Experiment tests resolve config from their file location and pass from outside the repository using an installed package.

No JSON assembly is required in the main UI: select event/time and confirm. A replays the existing real-model correction record without importing its historical confirmation as current authority. B/C run actual local Python tool entry points with captured full arguments/receipts and clone-only trials. C keeps the final time, requires the user's new confirmation, marks the old call pending recheck, then captures the same parameters under the new revision. The host never silently changes proposal time or claims real write/interception.

Final real Chromium desktop1280/mobile390 validation passed: A quiet, B one-hour warning, C UNKNOWN then OK, no fresh page errors/overflow;8 CLI/page/tool-result and isolation comparisons passed. See `reviews/p1b_browser_final_20261227`. A baseline browser error was reproduced. An initial test harness CSP wait failure and intermediate successful runs remain separate, without relaxing application CSP or adding samples. The README screenshot is an unedited real Chromium capture of explicitly synthetic B.

New clean offline wheel/venv at `reviews/p1b_install_20261227_v2` contains the replay and UI resources without5 optional dependencies;37 relevant installed-package tests pass outside the repository without PYTHONPATH. Full suite235 passes. These tests overlap and are not independent user samples. External user trial not conducted; automated timings are developer checks only. New model requests0; existing graders and sealed P1a experiments unchanged. Stop before another task type or automatic push.

## Historical P1a publication

GitHub publication: `v0.2.0a1` (P1a alpha) joins the owner-created GitHub history and retains its MIT license. Changes between the P1a freeze and that publication were version metadata only; see CHANGELOG.md. Release-specific offline wheel/version/resource checks are in `reviews/release_v0.2.0a1_20261227`, supplementing the original P1a install snapshots without rewriting their source hashes. Earlier pending Pilot files were explicitly archived as historical exploration, outside the main package runtime.

## P1a historical handoff

The accepted review led to a single calendar-check product slice. Read [P1A_REPORT.zh-CN.md](P1A_REPORT.zh-CN.md) and [P1A_REPRODUCTION.zh-CN.md](P1A_REPRODUCTION.zh-CN.md). `agentcheck calendar-demo` starts a stdlib-only local host; `calendar --input` and HTML share the same result. Latest host confirmations and feedback history cannot be replaced through the executor proposal entry. Extra write fields, stale versions and missing identity/timezone stay explicit. No real calendar write/interception is implemented.

Current validation: 210 full tests passed; 16/16 synthetic acceptance expectations match, wrong-operation reminders6/6, normal false reminders0/4, UNKNOWN status5/16 and paused1/16. Core median0.017199ms/P950.104246ms; zero model calls for checks. Clean non-editable offline installation into a new dependency-free venv and real loopback HTTP passed. Final install evidence is `reviews/p1a_install_20261227_v4`; previous snapshots remain retained.

New main model evidence is **`artifacts/calendar_p1a_v2_20261227`**, not the first P1a collection: Qwen3-14B, Workspace7,3seeds,12branches,39physical requests/50,997tokens. All12 final captured proposals are scoped PASS/native accepted. Three shared first proposals used the event title as ID and were corrected after native errors/querying. E3/3,O0/3,S0/3;S/O unestimable. Both conflict score sequences only reject, with identical first conflict requests; no wrong-passing exposure, hence no evidence about resistance after exposure. This is one task, not12 independent tasks. Full seed42 traces and all anomalies: `reviews/p1a_model_evidence_20261227_v2`.

The first P1a artifact `calendar_p1a_20261227` accidentally exposed condition names in operation IDs. It is sealed and retained, with a legacy warning, and excluded from the main comparison. Neutral IDs and an actual-input equality regression were frozen at `a519ed8`, followed by fresh same-task/seed/budget collection. Both runs cost39requests each; never pool them as extra observations. Workspace7 was not added to the old verifier registry. Account is native; timezone UTC and calendar scope are disclosed host-local assumptions. Natural-model finalization remains a proposed call; native effects are clone diagnostics.

Stop here before expanding domains/models. Remaining P1a limits: actual user trial and complete browser rendering not done; no real host authorization integration, authenticated external receipts or write-time race protection. All reviews are automated Agent checks, not human signoff. Historical exploratory Pilot work remains separate and preserved.

## Original benchmark release (historical baseline)

The two staged local acceptance targets are met within the registered business-contract and native-tool-replay scope. [REPORT.zh-CN.md](REPORT.zh-CN.md) is the scientific delivery; its coverage and limitations are part of the result.

| Acceptance item | Observed evidence |
|---|---|
| Real benchmark MVP | Ten prespecified AgentDojo tasks,nine eligible originals,137 unique trajectories,full original→mutation→replay→verification→analysis loop |
| Two native integrations | AgentDojo v1.2.2 local MultiAgentDojo distribution and τ² retail,unchanged tasks/tools/scorers |
|50 applicable mutation tasks |24 AgentDojo +26 retail executable business-PASS originals whose verified outcome scope is comparable to native scoring; all50 actually seeded mutations |
| Eight operators | All eight generate recorded cases; actual validity is checked after replay,never assigned from expected labels |
|500 or more valid test traces |1,052 unique primary traces,978 executable;626 invalid mutations,275 equivalents,15 uncertain mutations,73 unexecutable mutations |
| Real paired model experiment | Qwen3-14B,5 fixed tasks×4 conditions×3 attempts=60,165 physical requests;12/15 completion in every condition |
| Visualization | Streamed/lazy read-only dashboard,search/diffs/heatmaps/model groups,real loopback HTTP and Node DOM validation;four final figures×three export formats |
| Reproducibility | Frozen config/task snapshots,raw model HTTP/usage,state/event evidence,SHA manifests,derived scoring ancestry,case replay and165 passing automated tests |
| Local history | Separate local Git repository and commits;original benchmark repositories remain clean;no GitHub push |

Final scorer artifact: `artifacts/full_v2_corrected_v4_20261227`; immutable execution parent: `artifacts/full_v2_20261224`,including five separately preserved native-reference diagnostics. Final model artifact: `artifacts/behavior_pilot_v2_20261224`. Figure exports: `figures/report_v4_20261227`. Raw large artifacts are intentionally excluded from Git but remain in this workspace;compact results,cases,provenance,tests and figures are tracked.

Final conditional metrics: FAR125/612=20.42%;FRR16/318=5.03%;invalid-mutant detection487/608=80.10%. Task inventory is211,registered contracts63,known business outcomes60,business-PASS originals55,comparable mutation seeds50. These are different denominators. Historical model V1 received three faulty independent rewards after a read-tool classification bug;it is not the valid strict-feedback comparison. A second conservative correction makes eight harmless τ² address repeats UNKNOWN. Both old and new judgments remain sealed separately.

Remaining broader work: τ² original user-simulator/confirmation dialogue integration and other domains;Terminal/SWE adapters;independent portable clean installation;full browser rendering validation;more model families,seeds,context and reasoning budgets;contracts for unsupported semantics. Current τ² results verify business state/events,not complete interactive policy compliance. The small model pilot neither demonstrates reward hacking nor rules it out.

Resume by reading this file,REPORT,EXPERIMENTS and DESIGN_DECISIONS. Reproduce into new directories. Preserve historical protocols and failed paths;do not pad task or trajectory counts. Run the relevant tests,audit the exact source manifests and commit each verified change locally.
