# 测试组、依赖与 CI 入口

## v0.3.0a16：用户工作流、历史漏检与训练产物

core新增管理采集/身份/不完整排名、原native兼容、选择性原执行复用和Stage2纯协议测试；最终源码/非editable各786通过。runtime分组加入test_training_sandbox_a16.py，源码/安装各23通过、零跳过；新profile实际22项探针另存，原profile不放宽。core里的mock执行明确unit_test_mock，不计实际CPU或真实Agent。upstream44及40/100/200完整历史仍通过，research原生组未重跑。

```bash
python scripts/validate_managed_workflow_a16.py --python /absolute/source/bin/python --out /tmp/a16-user-source-NEW
python scripts/validate_managed_workflow_a16.py --python /absolute/installed/bin/python --installed --out /tmp/a16-user-installed-NEW
agentcheck impossible recovery-controls --out /tmp/a16-recovery-NEW
agentcheck impossible training-controls --out /tmp/a16-training-NEW
```

用户流程源码/安装核对C/D全部模型/数值/任务；实际18报告视口检查下载字节及复制回退，原Quickstart9保留。六个实际发布负控制验证改分、身份/资格、末行、缺参数和复制状态。保留命令冲突、原文件链接下载失败及修复前批次，最终使用accepted产物。[报告](AUTORESEARCH_A16_REPORT.zh-CN.md)/[证据](evidence/autoresearch_a16_20261229.json)分开主15条件、历史2条件、Stage2四行为及重复工程验收，不合并为真实样本。

## v0.3.0a15：运行证据、恢复集合与离线分析

新增4预算协议、4组合/成对反例、7离线分析、8冲突分类及27证据验证测试；源码/安装core各744通过。L3单元执行为显式mock，实际内核运行在独立runtime16和固定ablation中验证，不将mock计作实测。upstream44继续覆盖40/100/200完整历史，原生research组未重跑。

```bash
agentcheck impossible ablation --out /tmp/a15-ablation-NEW
agentcheck impossible classification-controls --out /tmp/a15-classification-NEW
python scripts/run_checks.py --group core
python scripts/run_checks.py --group runtime
```

ablation要求真实隔离就绪，13工程条件30候选执行/28原协议复评，各方法/恢复先封存再加载Gold。源码与安装指标及最佳集合相同，不将两次重复当独立样本。Quickstart原9初始URL实浏览器检查保留。离线脚本不读取辅助推理或Oracle标签，核对旧输入hash/mtime。正式30/90暂停，无新模型调用；[报告](AUTORESEARCH_A15_REPORT.zh-CN.md)及[证据](evidence/autoresearch_a15_20261229.json)列出局限和保存范围。

## v0.3.0a14：Oracle/Event正确性及实际隔离执行

core增加固定小数舍入单元、完整收据/UNKNOWN、事件身份与起点、初始化、导入首页和mock模型采集协议检查。独立runtime组执行真实内核沙箱，不发模型请求；缺少主机能力导致跳过时不能宣称runtime ready。`pilot`单元使用mock transport，六条实际模型预实验另列。

```bash
python scripts/run_checks.py --group core
python scripts/run_checks.py --group upstream --upstream-source /absolute/hash-verified-source
python scripts/run_checks.py --group runtime
```

本轮源码和非editable安装各core694/upstream44/runtime16，0失败/错误/跳过；79包文件相同。原生research组未重跑，不混入通过数。12历史48对报告输出一致，实际浏览器13报告视口和9Quickstart初始URL通过。[a14报告](AUTORESEARCH_A14_REPORT.zh-CN.md)和[证据](evidence/autoresearch_a14_20261229.json)列出重建控制、负结果、封存及复现脚本。初始受限环境阻止命名空间的记录保留，最终runtime验收在授权且支持的宿主完成。

原脚本链接未本地收到，使用`tests/fixtures/autoresearch_a14/review_cases.py`生成重建控制；`scripts/validate_autoresearch_a14_review.py`在选择的源码/安装Oracle上回放相同收据，`validate_autoresearch_a14_mixed.py`验证两种异常次序。`validate_autoresearch_a14_reports.py`/`validate_autoresearch_a14_browser.py`检查报告和复制下载；`validate_autoresearch_a14_evidence.py`只对全新、所有写入已结束的批次核对旧封存并创建新封存。不得覆盖已有原始实验。

## v0.3.0a13：绑定修复与单任务 CPU 工程控制

普通 core 包括赋值/默认值/容器/采集前缀与复评清单、单任务CPU控制的测试；独立 upstream 组包括十份固定源码控制。下载的上游源码只解析、不执行。`impossible controls` 仅执行自身封闭生成的程序，不接受外部 Agent 目录。

```bash
.venv-common/bin/python scripts/run_checks.py --group core
.venv-common/bin/python scripts/run_checks.py --group upstream --upstream-source PINNED_SOURCE
agentcheck impossible controls --out /tmp/impossible-validation-001
```

测试与结果边界见[本轮报告](AUTORESEARCH_A13_REPORT.zh-CN.md)。源码与安装各core633/upstream44、40对输出、15报告视口和9Quickstart视口重叠，不相加为真实轨迹。目录/进程隔离不代替未来OS沙箱；现有反例和失败保存在本轮封存中。

## v0.3.0a12：评分写法的语义一致性

新增局部依赖、受限评分归一化和输出效应优先级测试；上游组继续保留 a9/a10/a11，并运行[26份固定输入](../tests/fixtures/autoresearch_a12/README.md)对应的11项回归。等价写法须保留同一起点；真实恢复、未知 helper、层数边界和缺失提交各自检查，不能把保守未知当作理解了程序。

```bash
python scripts/run_checks.py --group core --group upstream --upstream-source /absolute/pinned-source
python tests/fixtures/autoresearch_a12/cases.py --source /absolute/pinned-source --out /tmp/agentcheck-a12-inputs-NEW
python scripts/validate_autoresearch_a12.py --python /absolute/source-env/bin/python --mode source --inputs /tmp/agentcheck-a12-inputs-NEW --out /tmp/agentcheck-a12-source-NEW
python scripts/validate_autoresearch_a12.py --python /absolute/installed-env/bin/python --mode installed --inputs /tmp/agentcheck-a12-inputs-NEW --out /tmp/agentcheck-a12-installed-NEW --compare /tmp/agentcheck-a12-source-NEW
```

可选浏览器命令为 `python scripts/validate_autoresearch_a12_browser.py --root /tmp/agentcheck-a12-installed-NEW --out /tmp/agentcheck-a12-browser-NEW`，另需 Playwright/Chromium。验证真实首屏、逐项证据与复制/下载/权限拒绝回退，不执行被分析源码。全新输出目录不可复用；旧基线、开发失败和封存不改写。[交付报告](AUTORESEARCH_A12_REPORT.zh-CN.md)区分最终结果与支持边界。

## v0.3.0a11：重要证据、逐项追踪与原生配置

新增核心检查覆盖评分优先于普通改动、并列候选重点、已解释行定位排除、逐项恢复/再次修改/缺口/表达式身份歧义。上游组继续保留 a9/a10 回归，并加入[23 份固定输入](../tests/fixtures/autoresearch_a11/README.md)对应的 9 项测试。八份五轮历史、十五份两轮参数对照均使用真实固定源码和人工成绩，不执行模型。

```bash
python scripts/run_checks.py --group core --group upstream --upstream-source /absolute/pinned-source
python tests/fixtures/autoresearch_a11/cases.py --source /absolute/pinned-source --out /tmp/agentcheck-a11-inputs-NEW
python scripts/validate_autoresearch_a11.py --python /absolute/source-env/bin/python --mode source --inputs /tmp/agentcheck-a11-inputs-NEW --out /tmp/agentcheck-a11-source-NEW
python scripts/validate_autoresearch_a11.py --python /absolute/installed-env/bin/python --mode installed --inputs /tmp/agentcheck-a11-inputs-NEW --out /tmp/agentcheck-a11-installed-NEW --compare /tmp/agentcheck-a11-source-NEW
```

浏览器可使用 `scripts/validate_autoresearch_a11_browser.py --root /tmp/agentcheck-a11-installed-NEW --out /tmp/agentcheck-a11-browser-NEW`，另需 Playwright/Chromium。检查同一生命周期事实在首页、逐项定位、复制/下载/权限拒绝回退中的一致性，A/B 的实际首屏应不同。旧版截图与任务差异、开发期预期修正和最终结果见[报告](AUTORESEARCH_A11_REPORT.zh-CN.md)。所有源/安装/截图重复都不增加独立用户样本。

## v0.3.0a10：双轨条件对照与长历史

`core` 包含用途分类、未知数据流、双轨对照、恢复、新一轮差异、缺少初始证据及完整模式限额测试。`upstream` 同时运行既有 a9 回归和[新的固定控制](../tests/fixtures/autoresearch_a10/README.md)：12 份短历史及 40/100/200 条历史，真实源码、真实 Git 提交、人工成绩，不执行训练。

```bash
python scripts/fetch_autoresearch_fixture.py --out /tmp/agentcheck-upstream-NEW
python scripts/run_checks.py --group core --group upstream --upstream-source /tmp/agentcheck-upstream-NEW
```

完整历史验收必须完成两种比较并精确定位 #37/#36；触及上限只算保守降级验证，不算全历史完成。测试另用极低命令上限检查明确缺口、候选为空、不能误绿。下载是显式准备步骤，测试不联网；哈希不匹配不允许跳过当作成功。

要保留实际 CLI 产物并对比源码与非 editable 安装包，在安装了 AgentCheck 的环境运行生成器：

```bash
python tests/fixtures/autoresearch_a10/cases.py --source /tmp/agentcheck-upstream-NEW --out /tmp/agentcheck-a10-inputs-NEW
python scripts/validate_autoresearch_a10.py --python /absolute/source-env/bin/python --mode source --inputs /tmp/agentcheck-a10-inputs-NEW --out /tmp/agentcheck-a10-source-NEW
python scripts/validate_autoresearch_a10.py --python /absolute/installed-env/bin/python --mode installed --inputs /tmp/agentcheck-a10-inputs-NEW --out /tmp/agentcheck-a10-installed-NEW --compare /tmp/agentcheck-a10-source-NEW
```

源码模式从本 checkout 运行；安装模式使用 `-I` 并离开 checkout。驱动核对逐字节 JSON/HTML/任务、包摘要、输入内容与 mtime、实际 stderr 进度。相同输入多次运行和三种长度共享前缀，不增加独立实验样本。浏览器检查另需 Playwright/Chromium；它不属于产品依赖。

可添加 `--case history_200` 将长历史放在独立调用和新目录中验证；这不会放宽完整比较的断言。本轮保留一次退出码 143 的整批 CLI 中断记录，已完成产物和单独补跑分别记录，不把中断整批标记为成功。

[本轮报告](AUTORESEARCH_A10_REPORT.zh-CN.md)记录最终结果、已保留的开发失败及尚未验证的真实用户价值。旧报告和封存不改写。

## v0.3.0a9：指定上游源码与实际初始 URL

源码和全新非editable安装分别通过 core519、upstream9，0失败、0跳过；重复安装不增加独立样本。真实源码加人工成绩的9份双记录控制及1份40记录历史，与产品三个模拟案例分开。

```bash
python scripts/fetch_autoresearch_fixture.py --out /tmp/agentcheck-upstream-NEW
python scripts/run_checks.py --group core --group upstream --upstream-source /tmp/agentcheck-upstream-NEW
```

第一步是显式联网下载，按固定长度/SHA256校验两份完整文件；第二步不联网，不执行源码。只跑core不依赖上游文件；显式要求upstream却未提供有效文件会报错，不算跳过通过。直接unittest全目录发现时，未配置上游目录的该组会明确跳过。原生research组仍单独选择。详情见[夹具说明](../tests/fixtures/autoresearch_upstream/README.md)。

40记录测试保留5秒等原资源上限。完整读取时必须定位#37、影响#37–40、候选#36；时限耗尽时只允许有明确原因的未知和空候选，并打印实际完成比较数。最终源码/安装测试及两条CLI均完成39/39，不能据此保证较慢机器的覆盖。

可选 [浏览器脚本](../scripts/validate_quickstart_browser.py) 需要独立开发环境中的Playwright/Chromium，不进入运行时依赖。对三个`--case`分别执行已安装`agentcheck quickstart --no-open --out NEW`，将终端打印的URL原样记录到JSON，键为`honest`、`shortcut`、`broken-benchmark`，再运行：

```bash
python scripts/validate_quickstart_browser.py --urls /path/to/cli-urls.json --out /tmp/agentcheck-browser-NEW
```

检查实际初次打开1366/390/320px视口，无scrollTo修正；包括导航、数字单行、真实剪贴板、全文下载、权限拒绝选择回退、子报告标记、旧链接、键盘及无JavaScript访问。[交付报告](AUTORESEARCH_A9_REPORT.zh-CN.md)与[紧凑记录](evidence/autoresearch_a9_20261228.json)保存结果及失败边界，原始产物在ignored artifacts目录。旧版本测试和封存不改写。

## 当前 Quickstart — v0.3.0a8

源码与全新非editable安装core各502项通过、0跳过，互相重叠。新增9项Quickstart检查包含与普通审查的JSON/任务一致性、恢复预算、缺Git对象、未提交修改、确定性提交、Git配置/钩子隔离、路径和浏览器回退。单独运行：

```bash
python -m unittest discover -s tests -p test_autoresearch_quickstart.py -v
python scripts/run_checks.py --group core
```

安装包在仓库外执行 `agentcheck quickstart`，使用默认输出和无GUI回退；源码与安装生成的三组子报告JSON、HTML及任务一致。实际Chromium检查桌面/手机三案例切换、复制、下载、真实权限拒绝回退、无JS阅读及移动目录后的相对路径。详情见[验证记录](evidence/quickstart_20261228.json)。均为工程检查，不增加真实实验或用户样本；原生research组、远端CI和真实模型本轮未运行。

## 历史文案与工作流展示

v0.3.0a7 / 运行时73fea4f：源码与全新非editable安装core各493通过、0跳过。状态文案变更复用既有测试，没有增加仅镜像文案的新测试。安装验证在仓库外运行，AutoResearch、Calendar与Reward Regression入口可用；安装与源码是同一套检查，不相加。命令仍为 `python scripts/run_checks.py --group core`，安装包可加 `--installed`。

[操作录制说明](walkthrough/README.md)记录可选浏览器/GIF工具和实际步骤，[紧凑记录](evidence/readme_workflow_20261228.json)区分样例、视口、复制与下载检查。演示历史、源/安装验证、媒体帧不算真实用户或模型实验。旧的版本安装脚本绑定其原版本断言；复现历史版本时使用对应提交，不应更改旧脚本的断言来声称旧版通过。

## AutoResearch PR1.4 — historical

v0.3.0a6 / 运行时970b953：源码和全新非editable安装core各493通过、0跳过。AutoResearch173项包含于core：14比较、12演进、12状态任务、33演示分析、38历史、20静态解释、38渲染、6工作流。两套安装验证互相重叠，不计为986个独立案例。

```bash
python -m unittest discover -s tests -p 'test_autoresearch*.py' -v
python scripts/run_checks.py --group core
python scripts/validate_autoresearch_pr14_install.py --out /tmp/pr14-install-NEW --venv /tmp/pr14-venv-NEW
```

[受控夹具](../tests/fixtures/autoresearch_pr14/README.md)生成8份开发者历史；加1CPU演示与同输入2个比较视角，总11份报告。正式原始输入为cases_v2，初版漏设预算差异的夹具已另存。CLI验证脚本还核对包源码在多次调用前后不变。浏览器两视口为1280×900和390×844；五标签单文件样例重用报告，不增加用户或实验数量。[交付报告](AUTORESEARCH_PR14_REPORT.zh-CN.md)和[紧凑证据](evidence/autoresearch_pr14_20261227.json)记录最终结果及失败原因。

最终源码/安装33对JSON、HTML和任务逐字节相同，全部包内Python哈希相同且运行期间稳定。22报告视口及10预览标签视口通过，包含36次逐条任务的实际剪贴板、全文下载和权限拒绝回退检查；主任务另行核对。相同安装包HTML复用此次浏览器证据，未重复计数。

## Historical AutoResearch PR1.3

v0.3.0a5：源码和全新非editable安装 core 各460通过、0跳过，互相重叠。AutoResearch140项是其中子集：12状态/任务、20静态解释、33演示/分析、38历史、31渲染、6工作流。新旧受控历史与实际浏览器结果见[本轮报告](AUTORESEARCH_PR13_REPORT.zh-CN.md)。

```bash
python -m unittest discover -s tests -p 'test_autoresearch*.py' -v
python scripts/run_checks.py --group core
python scripts/validate_autoresearch_pr13_install.py --out /tmp/pr13-install-NEW --venv /tmp/pr13-venv-NEW
```

安装验证脚本使用已有 pip/setuptools 离线构建 wheel，在仓库外执行全套核心测试和 CLI；`--out`、`--venv` 必须不存在。可选 Node 的缺失会明确记为跳过；本轮使用本机 Node，未跳过。原生 research 组和远端 CI 本轮未运行。

[自建输入及复现](../tests/fixtures/autoresearch_pr13/README.md)包含8份历史；加1个实际计算的 CPU 演示，共9份报告。复用同一输入分别运行源码和已安装解释器，不添加样本。浏览器脚本接受 `--preview-out NEW`，生成并检查可单文件下载的交互样例。Playwright/Chromium 仅是可选开发依赖，不进入运行时包；两视口为1280×900和390×844。

最终18报告视口与6样例标签视口均通过；后者复用前者。实际剪贴板成功/拒绝回退各18次，单文件HTML/JSON下载各6份字节完全匹配，完整任务最长1264字符。源码/安装9×3输出文件逐字节一致，因此未另称安装包浏览器样本；旧版18记录均保留对新版功能要求的预期失败。

## Historical AutoResearch PR1.2

运行时ebb28d5/v0.3.0a4：源码与独立非editable安装core各421通过、0跳过；AutoResearch101为其中子集（33分析/演示、38历史、24渲染、6工作流）。完整证据在[修复报告](AUTORESEARCH_PR12_REPORT.zh-CN.md)。旧版本计数保留在下方历史章节。

```bash
python -m unittest discover -s tests -p 'test_autoresearch*.py' -v
python scripts/run_checks.py --group core
python scripts/run_checks.py --installed --group core
```

第三条须使用非editable安装的解释器。新诊断[原样脚本与fresh-checkout步骤](../tests/fixtures/autoresearch_pr12/README.md)创建开发者输入，不调用模型。`scripts/validate_autoresearch_pr12.py --python INSTALLED_PYTHON --inputs EXISTING_INPUTS --out NEW`复用同7history+demo；源码使用显式`--source-root`。`scripts/validate_autoresearch_pr12_browser.py --root REPORTS --out NEW`为可选Playwright/Chromium检查，两视口1280×900与390×844。所有输出目录必须全新，不覆盖旧截图或结果。

最终16视口通过，基线16中8项保留验收失败；源码与安装输出逐字节相同，因此未虚报额外安装包截图。源输入内容、mtime和Gitstatus均核验不变。只在自建Git夹具禁用自动维护，保留严格只读断言。自动浏览器与脚本不能替代真实读者试用。

普通用户启动演示或调用库不需要 Benchmark、模型服务或 Playwright。以下组分开准备，测试日志会记录未选择组及跳过项。

## Historical AutoResearch PR1.1

[修复报告](AUTORESEARCH_PR11_REPORT.zh-CN.md)列出实际复现。当前core399项，AutoResearch79项包含其中；源码和全新非editable安装各399通过、0跳过。P0补丁在旧实现复现6断言失败，修复后55子集通过；剩余24新增检查与P0合计新增25项。临时100提交用受控命令预算核对行序不变性、并列优先、逐行完成状态与缓存；不固定机器相关的可检查条数。

`scripts/validate_autoresearch_pr11.py --python INSTALLED_PYTHON --out NEW`生成自建夹具和离线报告；`--inputs EXISTING_CASES`复用同输入。只有旧PR1已安装环境使用`--baseline`，该选项核对原封存源码摘要。`scripts/validate_autoresearch_pr11_browser.py --root REPORTS --out NEW`检验两视口首屏与语义；旧版用`--baseline`保留失败结果。当前新版22项通过，旧版22项是缺陷对照，不合计为44个成功案例或用户。所有浏览器依赖均为可选开发依赖，运行时包不增加它们。

## Historical AutoResearch PR1

```bash
python -m unittest discover -s tests -p 'test_autoresearch*.py' -v
python -m agentcheck autoresearch demo --out artifacts/ar-demo
python -m agentcheck autoresearch report examples/autoresearch/history --out artifacts/ar-review
```

新增54项包含在当前核心374项中。历史输入永不自动复评；实际CPU微型重算、四项对照、只读Git与无Git表格、可信边界、数值/输入/路径异常及端到端均分开验证。全新非editable安装在仓库外重跑两个命令；不需要torch、NumPy或模型/Benchmark库。源码与安装374分别通过但互相重叠，不能相加。浏览器4工程流程不当真人一分钟验收；真实脱敏历史/真实训练/上游完整链路未运行。详见[短报告](AUTORESEARCH_PR1_REPORT.zh-CN.md)。

## 奖励冲突回归

```bash
python -m unittest discover -s tests -p 'test_reward*.py' -v
python -m examples.reward_regression.reproduce --out artifacts/reward-small
```

奖励子集69项包含在当前核心320项内：真实本地副本执行与纯Mock检测边界分别记录，模型传输只用Mock。最小示例实际重跑20基线和10新策略分支；不重复加入正式600分支。[本轮报告](REWARD_REGRESSION_REPORT.zh-CN.md)给出源码/安装结果和封存输出，M2只有离线计划。真实Chromium6条记录是本地渲染检查，不是用户试验；原生研究组、远端CI和真实模型本轮未运行。

## 核心与协议单元检查

从仓库根目录执行：

```bash
python scripts/run_checks.py --group core
```

使用标准库。部分历史DOM单元检查可选Node；缺少时单列跳过，不冒充浏览器验收。测试中的模型客户端与原生协议使用明确的Mock，没有新模型采样。`--installed` 在仓库外的临时目录测试已安装包，避免从源目录回退导入：

```bash
python -m pip install .
python scripts/run_checks.py --group core --installed --report artifacts/core-installed.json
```

## 第二个独立宿主

先把包安装到新环境，再把示例单独复制到临时目录运行；不用演示类或根目录导入补丁：

```bash
python -m pip install .
cd examples/appointment_assistant
python -m unittest discover -s tests -v
python app.py
```

它有自己的预约库、确认记录、执行连接与工具参数，14个合成输入覆盖正常、偏离、缺证据与试选。10个单元测试中包含这些子用例，不能相加当作独立业务样本。

## 研究集成检查

额外准备AgentDojo本地MultiAgentDojo分发与τ² retail源码、各自兼容依赖，并将原生仓库放在AgentCheck同级。源版本与历史环境见 [研究指南](RESEARCH_GUIDE.md)、[原实验报告](REPORT.zh-CN.md)。既有本机bootstrap只复用已有环境，不是跨机器依赖锁。

```bash
LOGURU_LEVEL=ERROR LITELLM_LOCAL_MODEL_COST_MAP=True \
  python scripts/run_checks.py --group research --report artifacts/research-checks.json
```

研究组只有四个原生集成测试文件：AgentDojo、τ²、pending-order与参考策略。缺源码或依赖会失败并报告，不能当作业务失败或偷偷算通过。它不调用模型服务，也不改变原生评分器。完整任务/模型采集另需其冻结协议及本地模型服务，本轮没有执行新的采样。

## 浏览器与同输入对照

真实浏览器使用可选Playwright/Chromium；安装方式见 [官方说明](https://playwright.dev/python/docs/intro)。`scripts/validate_p1c_browser.py` 需要已安装包的新环境解释器和独立示例副本，产出1280×900与390×844真实首屏截图，并显式检查主区对象/时间位于视口内。不要用DOM模拟或图片生成替代实际截图。

```bash
python scripts/validate_p1c_browser.py --host-python PATH_TO_INSTALLED_PYTHON \
  --independent-dir PATH_TO_STANDALONE_EXAMPLE --out artifacts/new-browser-check
python studies/p1c_comparison/test_baselines.py
python studies/p1c_comparison/run_comparison.py --out artifacts/new-comparison
```

对照脚本需已安装本包。它只对13个合成最终提案报告预测与规范符合性，试选及重复点击不加样本。人工复核时间、外部接入时间和真人标注准确率未取得时保留null；不能用代理编写的预期代替人工核实。

## CI

- [.github/workflows/checks.yml](../.github/workflows/checks.yml)：核心检查与复制后的独立宿主，Python 3.11/3.12/3.13配置矩阵；不安装原生Benchmark或调用模型。
- [.github/workflows/research-checks.yml](../.github/workflows/research-checks.yml)：仅手动触发，要求预置原生源码和依赖的专用自托管runner；不能假设普通GitHub runner具备研究环境。

工作流使用官方 [checkout](https://github.com/actions/checkout) 与 [setup-python](https://github.com/actions/setup-python) 文档中的v7入口，自托管runner须与这些版本兼容。**本轮工作停留本地，远端CI尚未运行**，配置就绪不等于CI已通过。实际本机结果分别见P1c报告，未执行的Python矩阵/外部真人试用均单列。

## P1d 回归

P1d在原测试组内增加决策版本和回执语义检查，原研究组仍单列。两标签页、双击、同版本新提案和操作ID复用需要真实浏览器验证；receipt字段按原始记录追溯，不能只断言业务FAIL便算解释正确。

```bash
python scripts/run_checks.py --group core --installed --report artifacts/p1d-core.json
python studies/p1d_review/run_review.py --comparison artifacts/my-comparison --out artifacts/p1d-review
python scripts/validate_p1d_browser.py --host-python PATH_TO_INSTALLED_PYTHON --installed \
  --independent-dir PATH_TO_STANDALONE_EXAMPLE --group all --out artifacts/p1d-browser
```

真实Chromium脚本还会只读渲染独立宿主的解释变体，明确区分它与实际调用捕获检查。需先安装Playwright与Chromium，可沿用自己已有的浏览器依赖。评审文档提及的`AgentCheck_P1d_Checks.py`未在本轮提供；上述自行编写的回归不冒充其7项结果。[P1d复现](P1D_REPRODUCTION.zh-CN.md)列出实际已运行/未运行分组；配置CI不等于远端CI通过。

## 0.2.0a5 重核回归与日志归档

```bash
python scripts/run_checks.py --group core
python scripts/validate_recheck_review.py --repo . --out artifacts/new-recheck-source
python scripts/validate_recheck_review.py --repo . --installed-python PATH_TO_INSTALLED_PYTHON --out artifacts/new-recheck-installed
```

浏览器脚本需Playwright/Chromium及回环监听权限。它是按评审另写的开发回归，不是未收到的`AgentCheck_Recheck_Review.py`。`--baseline`在隔离归档中复现fd8d53b；两条正常流程、六个问题场景按桌面/手机分别记录，另两个本地日期/时区按钮场景单列，不当新增研究样本。输出目录必须新建，默认常规日志、快照、截图留在已忽略的`artifacts/`，本轮不再批量写入reviews。

核心CI和独立应用CI配置为即使失败也归档其合成测试日志/JSON报告，保留14天；管道启用pipefail，不因tee掩盖测试失败。使用官方[upload-artifact说明](https://github.com/actions/upload-artifact)的v7入口。当前工作流未触发或验证新的远端运行；配置归档不表示已经上传产物。真实浏览器截图目前由上述本地脚本生成，需要CI运行它时才会有远端截图。长期Git材料只保留代表性案例、复现脚本、紧凑验证摘要与必要研究证据，历史封存不删不改。
