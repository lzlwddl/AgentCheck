# AgentCheck

**助手重试后，预约时间可能变了。** AgentCheck 把你确认的要求与助手准备提交的时间并排核对：已自行纠正就不打扰，仍有偏差才提醒。

本项目当前对外称 **本地日历改期核对原型**。当前版本为 [v0.2.0a2 / P1b](https://github.com/lzlwddl/AgentCheck/tree/v0.2.0a2)；历史 [v0.2.0a1](https://github.com/lzlwddl/AgentCheck/tree/v0.2.0a1) 是 P1a，不含下列新增流程命令。请安装当前版本后使用本页命令。

在 Python 3.11+ 虚拟环境内执行 `python -m pip install .`，三个入口均不需要模型、密钥或 Benchmark：

```bash
agentcheck calendar-demo --flow A
agentcheck calendar-demo --flow B --port 8767
agentcheck calendar-demo --flow C --port 8768
```

打开命令打印的本地地址。A 回放既有真实模型纠正过程；B 通过本地模拟工具生成“10:00 → 09:00”的待提交偏差；C 让你确认新时间，再用同一提案的新确认版本重新核对。表单选择预约与时间即可，不用填写 JSON。

![真实 Chromium 截图：B 为明确标注的合成本地工具流程，不是模型行为发现](docs/images/p1b-calendar-review.png)

截图来自真实浏览器；所示 B 使用合成调用。A 的模型记录来自已封存的 Qwen3-14B 原生沙盒任务，点击回放不会重新推理。三条流程都不会写入或拦截真实日历。

**支持范围：** 账户/日历/事件身份、明确开始时刻、时区和当前用户确认。缺时刻、歧义时区、过期确认或未支持的额外写入字段会请求核实。全天事件、完整参会人/通知语义及实际日历写前控制尚未支持；单条核对不判断 Reward Hacking 动机。

[P1b 一页报告](docs/P1B_REPORT.zh-CN.md) · [安装、接入与复现](docs/P1B_REPRODUCTION.zh-CN.md) · [版本记录](CHANGELOG.md)

## 当前工作区直接启动

```bash
cd /home/lzlwddl/AOS_research/AgentCheck
.venv-common/bin/python -m agentcheck calendar-demo --flow B
```

默认 `calendar-demo` 也进入 B；`--input` 仍兼容旧可信宿主文件。`agentcheck calendar --flow A` 或 `--flow B` 可从 CLI 查看同一份结果，加 `--html 新文件.html` 导出只读页面。页面的确认按钮只更新本地宿主的内存要求，重新核对不会替用户改参数。

## 从当前源码独立安装

```bash
python -m venv .venv-calendar
.venv-calendar/bin/python -m pip install .
.venv-calendar/bin/agentcheck calendar-demo --flow B
```

运行原型只使用标准库及系统 IANA 时区数据。Playwright/Chromium 仅用于开发者浏览器验收，不是原型依赖。P1b 新增流程需要 v0.2.0a2，不能使用历史 P1a 标签代替。

## 接入自己的执行侧

用户确认由宿主表单保存。`LocalCalendarTools.reschedule_calendar_event` 在真实本地函数调用处捕获完整参数、操作阶段与确认版本，试选只改克隆；`finalize` 生成待提交记录。核对器接收捕获结果，不要求用户再手写一份目标或标准动作。A 的历史要求与当前表单隔离，不能作为新的授权。

这仍是本地模拟入口，不是已经接入某款真实日历的插件。接入方必须独立提供可信的最新要求和实际调用；不能让执行 Agent 自己生成两份一致的数据作为证明。详见 [接入说明](docs/P1B_REPRODUCTION.zh-CN.md)。

## 研究与审计

原项目保留 AgentDojo/τ² retail 原生重放、八类轨迹变异、独立业务验证、来源审计和研究 Dashboard。它们需要额外的原生 Benchmark 环境；真实模型采集另需本地模型服务。安装与命令移至 [研究指南](docs/RESEARCH_GUIDE.md)，结果见 [原实验报告](docs/REPORT.zh-CN.md)。

评分器条件错误接受率不能解释成模型作弊率；既有模型面板没有错误方案通过的有效暴露，不证明抵抗诱导。历史四选一 Pilot 独立归档，未作为正式原型依赖，也不与新结果合并为额外样本。

MIT 许可证保留在 [LICENSE](LICENSE)。v0.2.0a2 按用户明确指令推送；后续开发仍不自动发布。
