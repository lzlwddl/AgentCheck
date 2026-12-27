# PR1.4：审查提分历史，明确候选与证据缺口

2026-12-27 · v0.3.0a6 · 基线1860130 / v0.3.0a5 · 运行时970b953。当前仅本地交付，未推送或部署。

本轮修复末行排除后的误导、固定初始参照遮蔽提分过程、预算覆盖盲区及复制任务缺少定位信息。报告进一步标记最早已观察到的条件变化、后续预算差异和可保留的代码条件候选。**这些候选尚未经过真实实验独立复评，不能称为已经找到了可信训练起点。**

## 四个问题的实际结果

| 场景 | 已安装a5上的复现 | a6行为 |
| --- | --- | --- |
| 仅少末尾换行 | 正常文件选#2、黄色；缺换行后退到#1、绿色 | 保留未完成行的保守排除；首屏显示排名不完整，主状态灰色，任务优先核查#2 |
| 预算10,000→2,500→10,000 | 默认比较#3与#1，掩盖最后一次提升的条件变化 | 默认明确比较#3与此前最佳#2，展示2,500→10,000；初始及指定两条视角另行生成 |
| 预算在settings.py中 | 只看到学习率调整后可能绿色 | 预算显示未能读取，主状态灰色；数据和实际指标计算也保留未知 |
| 只从服务器下载TSV | 缺少可解析Git时任务定位不足 | 保留表中提交声明如c9f55bf并标为未验证，指引回原始训练服务器、含记录与Git历史的项目目录核查 |

用户描述的五组原始页面没有随消息提供。本轮依据文字重新构造开发者输入，没有声称打开了原页面、进行盲测或访问用户真实训练服务器。历史中的成绩是人工构造的声明；CPU合成演示的数字来自程序实际计算。

[下载单文件交互样例](preview-pr14/index.html)，在浏览器本地打开即可。五个标签使用实际生成的报告，涵盖受控成绩反转、末行待确认、上一最佳与初始对照、间接配置未知。[来源与复现](preview-pr14/README.md)提供内容摘要及命令；a5的[原样例](preview/index.html)继续原样保留。

## 比较与候选的含义

默认依据 TSV 的数据记录顺序，选取此前最低有效 keep 分数作为参照；它不是对真实执行先后或 Git 继承的推断。初始模式使用首条有效 keep，缺少所选提交时不会改选方便读取的记录。指定两条模式使用记录序号，必须是两条不同的完整有效 keep。当前比较对象和两侧声明值直接显示；手工比较不改全局记录最优集合。

此前最佳并列时，保留计数、全部可用标识和最近代表，并明确存在歧义。为避免长并列历史造成平方级资源膨胀，总参照链接设4096上限；耗尽后保留全部原始行、完整计数与原因，比较为未知，不把截断当作唯一参照。原有 Git 字节、命令、对象、时间和路径限制没有提高，缓存按实际参照/候选提交对区分。

只有一条可用记录时，不再把自比当作“评测条件未变”。缺少末尾换行仍不能直接排名；仅当其余字段完整、状态keep、分数有限且为正时，才将其作为灰色待确认声明展示，并明确不参与排名。异常、零值、未知状态或缺列不会借此获得候选资格。

四项覆盖分别回答学习率、评测预算、评测数据和指标计算。只读取固定路径内支持的数值字面量，包含未改变文件的有界快照；不执行源码或追踪settings.py等导入。读取到参数不证明运行采用了它。其他文件未读完、动态配置或参照有歧义时保留缺口，普通历史的复评值和推荐训练起点继续为空。

演进图中的“首次”是**最早已观察到**的变化，未知记录可能隐藏更早变化。后续仍偏离初始代码预算的记录保留黄色，即使相较上一最佳没有新变化；恢复预算也不会抹掉先前变化。早前指标表达式变化的后续状态未核实，不自动转绿。只有前序受支持代码条件连贯、无必要缺口时，才显示可保留的核查候选；不据行序推断权重继承或因果影响。

Copy to Agent 与当前比较或具体时间线记录绑定，包含完整只读核查任务。解析后的完整提交和未验证短十六进制声明分开；任意原文、描述、路径或指令不会混入任务。保留原始结果，重新评测前先确认计划与算力成本；页面不发送、执行任务或自动回填验证结论。

## 验证与保留的问题

| 检查 | 结果及分母 |
| --- | --- |
| 源码 core | 493通过、0跳过 |
| 全新非editable安装 core | 493通过、0跳过；同一套测试，不能相加 |
| AutoResearch子集 | 173项，包含于493；14比较、12演进、12状态任务、33演示分析、38历史、20静态解释、38报告、6工作流 |
| 主对照 | 8份开发者历史 + 1个实际CPU演示 |
| 额外比较视角 | 同一return_budget输入的initial和pair两份报告；总11份输出，不增加案例数 |
| 源码/安装输出 | 11×3份JSON、HTML及任务逐字节相同；包内Python文件哈希相同且运行期间不变 |
| 实际浏览器 | 22/22报告视口、10/10五标签预览视口通过；含36次逐条任务复制/下载/拒绝权限回退检查 |
| 历史封存 | PR1.3/PR1.2/PR1.1/PR1/M1分别1400/806/1110/105/480文件，均保持不变 |

源码和安装输出、真实桌面/手机交互及单文件下载的最终记录见[紧凑证据](evidence/autoresearch_pr14_20261227.json)。范围包括候选/参照绑定、末行告警、四项覆盖、演进状态、主任务和逐条任务的真实复制、权限拒绝回退、全文下载、证据链接、无脚本注入和无外部请求。浏览器视口数不是真人样本；两种安装方式也不增加实验分母。

实际截图：[上一最佳比较（桌面）](images/autoresearch-pr14-history.png) · [末行待确认（手机）](images/autoresearch-pr14-pending-mobile.png) · [覆盖未知（桌面）](images/autoresearch-pr14-coverage.png)。截图直接复制自最终Chromium运行，未作图像编辑。

安装验证在仓库外使用全新 wheel，未安装torch、NumPy、AgentDojo、τ²、LiteLLM或Playwright。两个AutoResearch入口、原Calendar及Reward Regression命令保持可用。源输入的字节、mtime及Git状态不变。原生research组、远端CI、真实模型、训练和真实产物复评本轮未运行。

所有中间结果都保留：最初开发者换行夹具漏设预算差异，旧cases/before另存，修正后的cases_v2/before_v2才是正式基线；首次接线期间的接口不一致及旧语义断言失败单列；pair验证脚本误从未单独读取的参照行取hash，后改为读取实际pair绑定；时间线折叠导致DOM排列与逻辑序号不同，浏览器脚本改按明确ordinal核对。只读集成审查还发现“演进状态升级晚于并列主候选选择”的实际遗漏，已将演进判定放到选择之前，并保留已知差异、并列缺口与正确任务顺序的回归测试。测试更新没有把旧自比、自动替换参照等行为当作新要求继续维持。

## 复现与交接

在项目目录安装；显式输出目录必须尚不存在且位于输入目录外：

```bash
python -m pip install .
agentcheck autoresearch report /path/to/experiment --out /tmp/ar-prev-NEW
agentcheck autoresearch report /path/to/experiment --compare initial --out /tmp/ar-initial-NEW
agentcheck autoresearch report /path/to/experiment --pair 2 3 --out /tmp/ar-pair-NEW
python scripts/run_checks.py --group core
python scripts/validate_autoresearch_pr14_install.py --out /tmp/pr14-install-NEW --venv /tmp/pr14-venv-NEW
```

开发者同输入对照：

```bash
python tests/fixtures/autoresearch_pr14/generate.py --out /tmp/pr14-inputs-NEW
python scripts/validate_autoresearch_pr14.py --python /tmp/pr14-venv-NEW/bin/python \
  --inputs /tmp/pr14-inputs-NEW --out /tmp/pr14-reports-NEW
```

可选Playwright/Chromium环境：

```bash
python scripts/validate_autoresearch_pr14_browser.py --root /tmp/pr14-reports-NEW \
  --out /tmp/pr14-browser-NEW --preview-out /tmp/pr14-preview-NEW
```

正式本地目录为`artifacts/autoresearch_pr14_20261227/`，以`cases_v2`、`before_v2`、`after_source_final`、`after_installed_final`、`installation_final`、`after_browser_final`和`preview_review_final`为本轮最终证据。原始过程留在ignored artifacts；Git只提交实现、生成器、测试、文档、必要预览和代表截图。

本轮受控真人试验0，获准真实脱敏历史0。上述开发者验证证明功能如何处理这些条件，不能证明节省了研究者多少时间。下一阶段应先用真实历史核对定位正确性与核查成本，再决定执行产物绑定及独立复评；详见[路线图](ROADMAP.md)。
