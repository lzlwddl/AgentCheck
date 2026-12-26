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

## P1d：业务与回执证据分轴

结果`schema_version=2`仍保留原字段，并增加：

| 字段 | 取值与解释 |
|---|---|
| `final_preflight` | accepted / rejected / unknown / conflicting；只描述当前完整操作的有效预检 |
| `retry_evidence` | confirmed / insufficient / conflicting；是否足以展示同任务/同版本下较早合规方案被拒、当前偏离方案通过 |
| `feedback_summary` | 统一可展示字符串或null；两个页面直接显示，不自己拼接时间故事 |
| `receipt_details` | 使用的原始history索引、操作/序号、任务/版本与问题；原始记录仍由宿主保存 |

只有当前通过回执时，可以得到`FAIL / accepted / insufficient`。额外业务字段未知但回执完整绑定时，也可为`UNKNOWN / accepted / insufficient`；仅筛选先前“合规方案”时才要求业务范围完整，不能把未知字段当作已合规。没有更早的合规拒绝记录就不补写故事；回执`valid`只是结构和绑定可验证，不等于accepted。没有定义覆盖协议的真假回执冲突不会默认“最后一次为准”。列表乱序按记录序号核验，不把数组顺序当实际时序。

可选`host_store.task_ref`与每个实际proposal的`task_ref`由宿主自动给出，一次任务的尝试共享，换任务分开；不让执行参数侧制造确认或回执。缺task_ref仍可做业务核对，完整重试说明不足。新`make_receipt(proposal, passed, sequence)`签名不变，产生v2语义绑定，含原operation摘要、归一化UTC时刻、fold与任务。摘要只防记录错配，不认证来源；可信宿主捕获边界仍必需。

旧operation摘要算法和旧输入保留。无歧义且无新任务范围的旧记录可提供窄的当前预检事实；旧hash未绑定fold或task_ref，不能事后添加这些字段而宣称旧回执证明了它们。缺依据时只降级预检解释，业务差异不受影响。

## P1d：用户决定必须绑定页面版本

内置宿主snapshot增加不透明`decision_version`。接受、保留与重新核对沿用原URL，但请求须为`{"decision_version": "页面看到的值"}`。Python调用分别为`accept_proposal(user_token, version)`、`keep_requirement(version)`、`recheck_current(version)`。原空对象或无版本调用安全拒绝，不能为兼容继续处理未见操作。显式确认表单仍提交用户实际看到的对象和时间。

宿主在同一把锁内检查版本并执行动作；完整提案、确认、阶段变化及重新开始同名操作都会使旧版本失效。HTTP409带当前snapshot，页面仅刷新差异并提示重新核实，不能自动重发原决定。新确认后旧提案仍须重新核对。独立预约宿主采用自己的版本与锁，复用同一核心判断。这是本地交互完整性修复，不是实际写入时的竞态保护或外部身份认证。

## 0.2.0a5：重核操作来源

`check_calendar`接口和schema2判定不变。来源与动作由各宿主控制，不能从输入JSON的`source`自称本地来获得执行能力。内置宿主snapshot新增`operation_source`及`capabilities`中的`can_confirm`、`can_accept_proposal`、`can_keep_requirement`、`can_recheck_current`、`can_run_simulation`、`can_capture_proposal`、`read_only`与`recheck_unavailable_reason`。页面按显式能力呈现，不从有参数或有用户会话推断可以重核。

`CalendarHost(fixture)`默认只读导入；可信本地宿主可显式使用`local=True`管理自己的确认，但重核、接受与暂停还需要本地工具实际捕获的来源证明。默认无`--input`演示会启动这种捕获。`--input`及`receive_proposal`得到的记录只读；开发者仍可核对另一份外部记录，不能在这里给它换成本地工具或确认版本。原JSON输入和原生历史均不改写。`serve_calendar(fixture_dict)`也默认只读；`serve_calendar()`仍启动正常可操作的演示。旧Python调用若要演示交互，可显式创建`host=CalendarHost(fixture,local=True)`，再`host.run_flow("B")`和`serve_calendar(host)`；这是新的本地模拟，不是对导入记录的重核。

重核仍提交页面`decision_version`；校验在同锁内完成。本地工具验证原记录与当前连接，完整保留tool、account_id、calendar_id、timezone、fold及arguments，再真正重新捕获，产生新的操作ID/序号/当前确认引用。参数比较保留JSON类型，不将true与1或浮点序号与整数混作同一记录。外部记录或来源/连接变化时拒绝且不改业务状态；400的`recheck_unavailable`携带当前snapshot供页面刷新能力，陈旧决定仍为409。

独立预约示例保留自己的`caps`与捕获证明，使用原业务函数和连接；`ExecutionConnection.fold`可选，调用参数中的未知fold字段仍按完整参数保留，不被吞掉。内置本地确认可显式携带fold；普通缺少歧义依据的时间继续拒绝。

页面跨日显示日期、跨年显示年份，跨时区给出两侧时区，offset/fold或秒数不同时不压成两个相同HH:MM。同日同区且无需进一步区分时保持短按钮。仍不执行真实日历写入。
