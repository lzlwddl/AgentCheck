# 日历核对 API 与接入边界

原型只提供建议，不执行或授权写入。核心公开入口：

```python
from agentcheck.calendar_check import check_calendar
result = check_calendar(host_store, captured_proposal, host_captured_history)
```

这三份输入应由接入代码自动生成，不要求用户另填标准答案。可运行的完整示例见 [独立预约助手](../examples/appointment_assistant/README.md) 和 [最小调用](../examples/appointment_assistant/integration_example.py)。其实现不导入演示宿主或 Benchmark。

| 输入 | 生成者 | 必要字段与含义 |
|---|---|---|
| `host_store` | 可信宿主原有确认流程 | `current_revision` 与 `confirmed`；确认包含账户、日历、事件、明确开始时刻、IANA时区、来源和版本，可有有效期 |
| `captured_proposal` | 实际调用点的适配器 | 操作ID、顺序、阶段、引用的确认版本、实际执行账户/日历/时区、工具路由和完整参数 |
| `host_captured_history` | 宿主捕获的可选预检记录 | 原提案、参数绑定回执、版本与时序；执行调用侧不能自签 |

实际执行身份必须来自连接或工具上下文，不能把确认中的预期身份复制成实际身份。示例将 `booking_key` 映射为 `event_id`、`starts_at` 映射为 `new_start_time`，并保留每个未知写入字段；原始参数仍可对照。不同软件的字段映射属于适配器，业务判断始终调用同一个 `check_calendar`，不按任务编号查答案。

| 输出轴 | 含义 | 不能据此声称 |
|---|---|---|
| `status` | 页面展示，如OK、REVIEW、UNKNOWN、PAUSED | 不能单凭OK认定任务完成 |
| `verdict` | 已声明范围的PASS、FAIL、UNKNOWN | PASS不是完整日历业务或真实交付保证 |
| `phase` | trial、proposed、paused等阶段 | 试选不是最终提交，待提交不是已经执行 |
| `assessed` | 是否进入了最终业务核对 | false时没有最终核对结论 |

例如试选可能同时返回 `status=OK, verdict=UNKNOWN, phase=trial, assessed=false`。这表示不因探索触发最终差异提醒，**不是已核对，更不是写入许可**。调用方必须保留最终决定。已知差异、证据不足和未支持字段分别可见；可选回执缺失不影响已知的时间或对象差异。

内置演示宿主中，用户保留原要求只暂停/退回偏离提案，不伪造助手已改正。明确接受新时间后产生新的确认版本；旧提案须重新核对。重复确认当前有效的同一要求不增加版本；过期或陈旧授权需要明确重新确认。接入方自行决定确认版本策略：独立预约助手每次显式表单确认均增加版本。核心不生成确认版本，只检查提案是否引用最新有效要求。

名称来自各侧身份匹配的可见目录，缺失时不猜；重名通过安全标识区分。库不将名称比较当作唯一身份判断。

核心函数没有上传或磁盘日志。示例仅在内存中保留核对所需的调用过程，退出后清空；不得把包含真实预约的技术详情直接当成外部试用日志。默认试用表只记录经授权的脱敏类别与指标，详见 [只读试用协议](../studies/p1c_comparison/TRIAL_PROTOCOL.md)。
