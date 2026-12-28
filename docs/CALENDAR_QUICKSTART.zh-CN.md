# Calendar 快速开始

[项目首页](../README.md) · [文档目录](README.md) · [完整 API](CALENDAR_API.md)

Calendar 模块核对**应用保存的用户确认**与**工具准备提交的实际调用**。当前支持日历改期中的账户、日历、预约对象和开始时刻，由调用应用决定是否提交。

## 运行本地演示

需要 Python 3.11+ 与系统时区数据。当前未发布 PyPI；从本地 AgentCheck checkout 安装到自己的环境：

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install .
agentcheck calendar-demo
```

Windows 可用 `.venv\Scripts\activate` 激活。打开终端打印的本机地址；默认端口为 8766，可用 `--port 8770` 修改。

内置案例中，你确认改到 **10:00**；10:00 预检被拒后，助手试选 **09:00** 并获得通过。页面区分三个问题：

| 结果 | 含义 |
| --- | --- |
| `verdict=FAIL` | 09:00 偏离你仍有效的 10:00 要求。 |
| `final_preflight=accepted` | 工具接受了这项候选操作，不证明符合要求。 |
| `retry_evidence=confirmed` | 同任务、同确认版本的完整回执支持先拒后通过这次重试。 |

选择“保留 10:00”会暂停这次改期；明确选择“改为 09:00”后，宿主保存新确认，再捕获并重新核对相同参数。同一时刻也可能对应不同预约，页面会分别展示用户确认的对象与实际调用对象。

这是合成本地示例，无需模型或 API 密钥，不写入真实日历。用完可在终端按 Ctrl+C 停止服务。

## 在 Python 中调用

安装后可在同一环境运行：

```python
from agentcheck.calendar_check import check_calendar
from agentcheck.calendar_host import example_input

case = example_input()  # 自带合成案例，不是外部日历数据
result = check_calendar(case["host_store"], case["proposal"], case["history"])

print(result["verdict"], result["final_preflight"], result["retry_evidence"])
# FAIL accepted confirmed
print(result["diffs"][0]["reason"])
# 提前 1 小时
```

`example_input` 仅用于查看接口。接入自己的应用时，分别从真实调用点收集：

- `host_store`：宿主已有的用户确认与确认版本，不由执行 Agent 自填。
- `proposal`：实际工具、执行账户、日历、时区及完整写入参数；不能从预期值反填执行身份。
- 可选 `history`：宿主记录的预检参数与回执。缺回执仍可核对当前参数，但不能补造重试过程。

先读 `phase` 与 `assessed`，再读 `verdict` 和差异。试选 `status=OK` 不等于最终 PASS，也不是写入授权。不能可靠解释的字段与证据保持 UNKNOWN。

## 导入记录与重核

导入的 JSON 只读展示：

```bash
agentcheck calendar --input /path/to/host-input.json
agentcheck calendar-demo --input /path/to/host-input.json
```

输入字段为 `host_store`、`proposal` 和可选 `history`。外部操作不能换成本地模拟的执行身份后当作通过。要重核，原宿主必须重新捕获同一个工具、实际身份、时区和完整参数；更新旧 JSON 的确认版本不能代替新捕获。

查看[独立预约应用示例](../examples/appointment_assistant/README.md)：它有自己的预约库、确认表单、执行连接和 `move_booking` 函数。该示例仍是合成工程接入，不是外部用户部署或真实日历写入。

[字段与阶段说明](CALENDAR_API.md) · [工作原理](ARCHITECTURE.md#从一次调用读懂框架) · [Calendar 历史报告](README.md#版本报告索引)
