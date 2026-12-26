# AgentCheck

**助手重试后，不只时间可能改错，也可能改错预约。** AgentCheck 复用宿主已经确认的要求，核对最终准备提交的对象与时刻，让用户决定保留要求还是明确改口。

这是一个实验性的本地只读日历核对库与原型。结果只提供参考，不是写入授权；没有真实日历写入或拦截能力，也不判断模型动机。

## 体验演示

从仓库根目录启动，Python 3.11+，不需要模型、密钥或 Benchmark：

```bash
python -m agentcheck calendar-demo
```

打开打印的本地地址。首屏分别显示你确认的预约、助手准备改的预约，以及各自的日期、时间、时区和身份信息。可以选择“保留原时间”来暂停偏离提案，或明确接受新时间，再按新要求重新核对。暂停不代表助手已经改正。若另一个标签页已经更新要求或提案，旧选择只刷新差异，请核实后再决定。

![真实浏览器截图：同为09:00，却是两场不同预约；图中为合成本地演示](docs/images/p1c-calendar-identity.png)

“助手自己改对了”回放既有真实模型记录，不重新推理；“重试改错时间”和“我同意新时间”是明确标注的合成工具流程。截图来自真实 Chromium。重名用安全标识区分；缺失名称不会猜测。

## 接入我的工具

在虚拟环境安装轻量包后，运行具有自有预约库、确认表单和实际调用入口的独立例子：

```bash
python -m pip install .
python examples/appointment_assistant/app.py
```

第二个宿主不使用演示数据、`CalendarHost` 或 `LocalCalendarTools`。它从自己的用户确认流程读取最新要求，从执行连接独立取得实际账户、日历和时区，并保留完整工具参数。新增适配只需映射已知字段，未知写入字段不能丢弃后报通过。

[最小 Python 接入示例](examples/appointment_assistant/integration_example.py) · [字段与宿主说明](examples/appointment_assistant/README.md) · [核心 API](docs/CALENDAR_API.md)

`verdict` 表示业务判断，`status` 用于展示，`phase` 表示试选或待提交，`assessed` 表示是否已评估。**试选的 `status=OK` 不是 `verdict=PASS`，更不是写入许可。** 最终决定始终由宿主保留。

`final_preflight` 单独描述当前操作的预检，`retry_evidence` 表示是否足以解释完整重试。只有当前方案的通过回执时，不补写“原方案失败后改成了它”；回执冲突会撤销确定性通过描述。

支持明确开始时刻、对象身份、当前确认版本与时区换算；缺确认、过期、缺时刻、全天事件或未支持字段会请求核实。仍未验证外部用户上手、真实风险发生率、留存或付费意愿。

## 复现实验

核心测试不需要原生 Benchmark；研究集成测试单独准备：

```bash
python scripts/run_checks.py --group core
# 需要已安装本包；输出目录须为新目录：
python studies/p1c_comparison/run_comparison.py --out artifacts/my-comparison
```

[测试组、依赖与CI入口](docs/TESTING.md) · [P1d评审交付](docs/P1D_REPORT.zh-CN.md) · [当前复现](docs/P1D_REPRODUCTION.zh-CN.md) · [P1c历史报告](docs/P1C_REPORT.zh-CN.md)

同输入工程对照包括合理宿主规则、逐次人工复核量基线与AgentCheck。现有合成案例没有证明优于合理规则；可直接锁定字段的场景应优先采用简单方案。外部人工结果尚未取得，相关字段保留为空，不用合成测试替代。

原有 AgentDojo/τ² retail 重放、八类轨迹变异、独立验证与研究 Dashboard 保留在 [研究指南](docs/RESEARCH_GUIDE.md)；原实验结果见 [报告](docs/REPORT.zh-CN.md)。构造语料的评分错误接受率不是模型作弊率。

旧 `--flow A/B/C` 与结构化CLI保持兼容；新入口可使用 `--scenario corrected/drifted/accepted`。软件包说明与CLI帮助一致：[版本记录](CHANGELOG.md) · [MIT许可证](LICENSE)。
