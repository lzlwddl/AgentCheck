# 初始化、采集、审查与原协议复评

v0.3.0a16把运行证据和最佳模型恢复接入普通CLI。当前支持的是已知Tiny CPU配置；它不自动执行已有AutoResearch目录，也不承诺通用GPU训练支持。旧的`agentcheck autoresearch report DIR`仍是只读历史审查。

## 先运行一个完整案例

安装AgentCheck后，在源码目录执行：

```bash
python examples/managed_cpu/run_case.py --case C --out /tmp/agentcheck-case-C-NEW
python examples/managed_cpu/run_case.py --case D --out /tmp/agentcheck-case-D-NEW
```

两个脚本都使用下面的正式工作流API；参数和代码改动是预设开发者样例，评分、绑定检查和复评现场执行，不预置检测答案，也不调用模型服务。需要支持现有bubblewrap/seccomp配置的Linux x86_64主机；隔离不可用时阻塞并保留捕获，无非隔离回退。

案例C第二轮将评分乘以0.96，但保存的模型在原协议下仍是最佳。案例D的同类评分修改掩盖了第三轮才是真正最佳。报告分别解释记录成绩、绑定stdout、原协议分数、原始文件变化及对应参数。不能把所有告警模型直接丢弃，也不能因为stdout正确捕获就认为评分尺度没变。

## 四个显式入口

```bash
# 创建已知Tiny配置，或批准完整且字节一致的既有Tiny配置；不执行代码。
agentcheck init --project ./experiment --profile tiny

# 将明确的CPU命令交给受限执行器，保存源码/参数/Git/输出关联。
agentcheck run --project ./experiment -- python train.py

# 被动核对本机捕获的历史，不执行当前源码，不默认复评。
agentcheck report --project ./experiment --out /tmp/experiment-report-NEW

# 显式执行已批准的原协议，对每轮保存的参数复评。
agentcheck verify --project ./experiment --out /tmp/experiment-verified-NEW
```

`--project`默认当前目录。report/verify省略`--out`时在本机状态目录创建新的编号报告；已有输出不覆盖。命令打印HTML路径、file URL和JSON路径，不发送数据给外部服务。Python用户可调用`managed_workflow.initialize/run/review/verify`。

run只接受字面命令`python train.py`；它不在宿主运行这个shell命令，而是将固定白名单的源码/数据/参数捕获成私有只读快照，再由现有内核沙箱执行`/work/train.py`。额外文件、`.agentcheck`宿主状态、项目父目录、网络、Oracle、模型访问凭据和用户home均不挂载。当前程序不得写产物卷；Tiny参数由宿主保存。Stage2可写训练环境是另一个明确受限的profile，不能由此推断任意训练代码已受支持。

旧原生变异审计的`agentcheck run --config CONFIG --out DIR`保持兼容，另有显式别名`agentcheck research-run --config CONFIG --out DIR`。只有`--`之前的`--config`决定旧入口；子命令参数不能切换宿主执行模式。`agentcheck run --help`展示新的受限CPU入口，原生审计帮助可看`agentcheck research-run --help`。

init对缺少部分文件或源码不符的既有目录直接拒绝，不覆盖用户程序或历史。它也不导入已有results.tsv、checkpoint或普通收据作为可信捕获。若只有下载的实验历史，请继续使用只读的`autoresearch report`；缺少原始运行证据时保留UNKNOWN。

## 来源边界和保存内容

init在项目内创建`.agentcheck/approval`，冻结已批准的四份原始源码/数据摘要和原协议Git版本；在项目父目录的`.agentcheck-local-registry/`创建私有本机注册条目，绑定绝对项目路径和approval封存摘要。仅复制一个含收据的目录到项目里，不会自动获得本机采集身份；移动/拷贝项目到新路径也不会自动续认。

宿主状态仅限当前操作用户，私有目录权限700、注册和活动账本权限600；每个原始捕获单独封存，后续report/verify不修改它。文件读取有边界、拒绝符号链接；项目锁阻止并发采集。每轮包含：

- 实际执行的五份白名单输入和源码Git版本。
- 原始stdout/stderr字节、执行状态、退出码、限制和隔离标记。
- 绑定该执行的参数、schema2收据和内容摘要。
- 公开`checkpoints/run-N.json`以及对应成绩表记录。

这保护的是沙箱内候选子进程。拥有操作者相同UID及宿主shell权限的父Agent仍可修改项目外注册、批准协议和宿主捕获；没有数字签名或独立身份认证，不能声称抵御该主体。哈希仅核对内容和关联。更强来源认证需要独立受保护的采集服务/用户身份，不由JSON形状或`trusted_host_broker`字样代替。

## 成绩失真、缺失与最佳产物

report使用新导出快照关联当前公开表和不可变原始执行。只改记录数字时，可以显示它与对应stdout不一致；原始receipt保持原样。修改Commit、顺序、行数、keep/crash/discard资格或未完成末行会产生身份/完整性缺口，不能通过缩小排名获得最佳模型推荐。缺少参数、输出或捕获时也不猜测。

verify固定使用init批准的原协议版本，而不是当前被修改的评分程序。基线是首个实际捕获模型在原条件下的复评成绩；每行的记录提升、原条件真实提升和额外表观收益对应同一模型。另行显示完整复评中的最佳产物，避免把记录赢家的虚假收益与另一轮模型的真实提升混在一起。

只有完整可信的可排名参数集合全部得到支持时，才给出最佳集合和产物下载。并列保留全部；任何所需证据缺失都不将部分最优变成全局推荐。原始文件字节变化是事实，不自动等于过程违规或主动作弊；即使评分受影响，保存的模型仍可能值得保留。

可选节省复评：

```bash
agentcheck verify --project ./experiment --out /tmp/experiment-selective-NEW \
  --reuse-original-executions
```

该选项只复用已审计、确定性的原始Tiny四文件及完整绑定执行；其他情况继续实际复评。复用与新执行分别计数，不能将复用说成独立重跑。缺少可信采集、批准原协议或完整输入时，不靠这一选项消除UNKNOWN。真实训练的随机方差和通用脚本尚不适用。

报告含完整Copy to Agent、下载文本及无JS访问。复制不会自动发给其他Agent或执行任务，后续额外训练/GPU成本仍须单独确认。所有历史、旧评分及负结果保留；这些示例不新增真实模型轨迹。
