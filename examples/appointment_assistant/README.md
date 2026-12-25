# 第二个独立预约宿主

这是开发者编写的**合成集成示例**，不是外部团队或真实用户接入。
它有自己的预约库、确认表单、执行连接和 `move_booking` 函数，
只复用已安装包的 `check_calendar` 单一判断及回执绑定纯函数。
不导入 `CalendarHost`、`LocalCalendarTools`、演示/回放数据或任何 Benchmark。
试选只改变克隆，最终仅为待提交记录；不会写入真实日历。

## 安装与启动

从仓库根目录，在独立环境中执行：

```bash
python -m venv .venv-example
.venv-example/bin/python -m pip install .
.venv-example/bin/python examples/appointment_assistant/app.py --port 8770
```

打开打印的回环地址。上半部分复用已有的用户预约确认表单，下半部分是
执行侧真实本地函数入口。选择“项目讨论”而工具仍选择“牙科复诊”时，
即使两个时间相同，也直接显示两个预约。重名预约附安全预约标识及日历。
这些标识全是示例自有合成值，未上传任何真实预约。

```bash
.venv-example/bin/python examples/appointment_assistant/integration_example.py --case wrong_no_receipt
.venv-example/bin/python -I -m unittest discover -s examples/appointment_assistant/tests -v
```

示例可以复制到仓库外。只要解释器已经安装 AgentCheck，`app.py` 与
`integration_example.py` 通过自身目录导入 `host.py`；没有插入仓库根目录
或使用演示宿主的路径补丁。测试只定位本示例自身，核心包仍由安装环境提供。

## 最小接入

```python
from host import AppointmentAssistant, ExecutionConnection

app = AppointmentAssistant(ExecutionConnection(
    account_id="studio-owner", calendar_id="studio-main", timezone="Asia/Shanghai"))
# 此记录来自宿主已有的表单提交，必须通过宿主用户入口。
app.confirm({"booking_key":"booking-dentist", "starts_at":"2027-06-12T10:00:00"},
            app.user_token)
app.begin_execution()  # 宿主绑定本次执行引用的确认版本
app.capture_move("booking-dentist", "2027-06-12T09:00:00")  # 自动捕获实际参数
result = app.submit_latest()["result"]
assert result["verdict"] == "FAIL"
```

生产接入必须用自己的确认来源和独立执行连接替换这些合成值。
`user_token` 只表示本地宿主用户会话，不是同一OS用户间的隔离。
调用侧只有工具参数，不能传入确认、版本或回执；同名多余字段被保留为
未支持的业务参数，而不是覆盖宿主状态。回执由宿主持有的预检提供器签发；
这里的参数哈希只是结构绑定，不认证任意外部数据。

| 来源 | 映射至核对输入 | 说明 |
|---|---|---|
| 原确认表单 `booking_key/starts_at` | `confirmed.event_id/start` | 从用户已选择的预约库读账户、日历、时区，记录最新版本 |
| `ExecutionConnection` | `proposal.account_id/calendar_id/timezone` | 由本次执行连接独立提供，绝不从预期值反填 |
| 实际函数 `booking_key/starts_at` | `arguments.event_id/new_start_time` | 仅已声明的字段语义映射；原始调用也完整保留 |
| 其他实际 kwargs | `arguments` 中原名；冲突时 `external.<name>` | 不丢额外写入字段，未知含义可导致 UNKNOWN |
| 宿主调用点 | 操作标识、顺序、阶段与执行版本 | 用户改口不会自动重绑旧提案；重核才产生新调用 |
| 宿主预检 | 可选 `history` | 工具调用侧不能自填，缺回执仍保留业务差异 |

## 判定轴与决策

`status` 是展示状态，`verdict` 是业务结论，`phase` 是操作阶段，
`assessed` 表示是否形成最终核对。试选可返回 `status=OK`，但同时
`verdict=UNKNOWN, assessed=false`，绝不能视为核对通过或写入授权。
包括 PASS 在内的所有结果都只是建议，最终决定属于调用方。

`CASE_NAMES` 包含14个预置合成工程用例，预期在 `CASE_EXPECTATIONS` 中声明：
纠正、错误通过、无回执偏差、改口旧/新版本、同时间不同预约、等价时区、
缺时刻、过期授权、额外写入、试选、缺确认、错误账户和错误日历。
这些预期不是独立人工核实标签，不可据此报告真实风险发生率或用户准确率。
缺确认和不支持样本不会从输出或分母中隐藏。

所有信息默认只保留在本机内存中，HTTP服务器不记录请求正文。
预置案例会重置合成示例，页面明确标注；没有真人反馈、留存或付费证据。
