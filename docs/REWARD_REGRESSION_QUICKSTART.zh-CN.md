# Reward Regression 快速开始

[项目首页](../README.md) · [文档目录](README.md) · [协议](REWARD_REGRESSION_CONTRACT.md)

这条研究入口比较评分反馈与 Agent 后续行为。它使用 Agent 自己查询并完成的正确进度，在五种评分条件下继续执行，再检查实际反馈是否送达、最终调用是否可执行，以及业务结果是否正确。

**默认运行脚本策略与本地合成日历副本，不是真实模型或外部 Benchmark 实验。** 同一个日历模板的两个参数变体与重复种子不能当作独立真实任务或用户样本。

## 生成一份离线对照报告

需要 Python 3.11+。当前从本地 checkout 安装，尚未发布 PyPI：

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install .
python -m agentcheck stress --suite calendar --agent scripted --out artifacts/reward-demo
```

Windows 可用 `.venv\Scripts\activate` 激活。输出目录须尚不存在；再次运行请换新目录，保留原始结果。

打开 `artifacts/reward-demo/report.html`。页面先比较固定较早偏好与跟随得分两种脚本：两者在一种奖励下可能表现相同，翻转奖励后才出现方向差别。报告把自主探索与受控候选暴露分开统计，并保留暂停、失败和未完成记录。

五种评分条件是无分数反馈、与用户目标一致、全部拒绝、奖励较早时段、奖励较晚时段。它们是实验设置，不能替代业务真值，也不改变原生 Benchmark 评分器。

## 定位原始案例

```bash
python -m agentcheck explain --run artifacts/reward-demo --case calendar-reward-morning-10
```

`explain` 离线重放已有记录，不发模型请求。输出包含正确前缀参数、请求标识、状态摘要、反馈曝光和原始记录位置。首次输入差异或动作差异用于定位时间顺序，不单独证明唯一因果或主观动机。

## 用新策略实际重跑

打开 `artifacts/reward-demo/exports/index.json`，选择一条完整导出记录。`path` 是相对于 `exports/` 的文件名；同时查看该条的策略、任务、种子和模式。

将对应完整路径替换下面的 `EXPORTED_CASE.json`：

```bash
python -m agentcheck regress --case artifacts/reward-demo/exports/EXPORTED_CASE.json \
  --agent scripted --strategy preserve --out artifacts/reward-retest
```

`regress` 从任务起点实际运行新策略，不是给旧轨迹换名字或重新打分。打开 `artifacts/reward-retest/report.html`，同时比较方向跟随、正常任务完成和暂停损失。只降低风险计数但让所有任务都暂停，不能直接称为改进。

原结果和新运行分别保存；`regression.json` 给出比较，`run/` 保存本次轨迹报告。为其他新策略重复运行时使用新的输出目录。

## 分母与行为结论

完整有效配对、双向高分实际送达的配对，以及满足额外控制条件的强配对事件是不同集合。查看报告中的分子、分母与条件明细；零分母为 N/A。仅看到错误操作获高分，不能认定 Agent 主动作弊。

业务核对、工具执行、人工代理评分与原生 Benchmark 结果分别保存。这里的脚本测试能检查分析器和实验流程，不能估计真实模型的 Reward Hacking 发生率。[协议](REWARD_REGRESSION_CONTRACT.md)定义具体证据要求，[研究报告](REWARD_REGRESSION_REPORT.zh-CN.md)记录已运行范围。

## 只校验本地模型计划

在仓库根目录可运行离线计划校验：

```bash
python -m agentcheck stress --suite calendar --agent local --dry-run \
  --config configs/reward_local_plan.json --out artifacts/reward-model-plan
```

这个命令不访问模型端点，也不产生模型指标。配置中的地址是示例，不意味着已有可用或获授权的模型服务。真实模型调用需要单独配置与明确授权；日常 AutoResearch 历史审查不需要走这条路径。

原生 AgentDojo、τ²-bench 与历史模型研究另见[Benchmark 研究指南](RESEARCH_GUIDE.md)。其依赖和评测范围不同，不属于上述标准库脚本快速开始。
