# P1b 接入与复现

当前版本 `0.2.0a2`，按用户明确指令发布为GitHub标签 `v0.2.0a2`；历史标签 `v0.2.0a1` 仍是P1a。P1b开发阶段未自动推送，本次单独授权仅用于发布；不接真实日历，不新增模型请求，不修改原生Benchmark评分和封存实验。历史安装与验收快照保留捕获时的“未推送”状态。

## 无需JSON的三条流程

```bash
python -m venv .venv-calendar
.venv-calendar/bin/python -m pip install .
.venv-calendar/bin/agentcheck calendar-demo --flow B
```

打开打印的地址，选择预约、目标日期时刻与时区，点击确认。B默认使用本地模拟牙科预约，也可选择项目讨论并替换日期时刻；合成冲突按当前已确认时间提前一小时构造，固定标为合成，并非模型自主行为。

- **A**：按钮“回放真实纠正案例A”。包内 `data/calendar_replay_a.json` 来自既有公开seed42/hidden记录，绑定原输入、清单和请求引用；显示错误标题ID、原生查询与ID5的正确拟提交。历史确认与当前宿主存储隔离，表单在回放时禁用；切回B/C恢复本地要求。
- **B**：按钮“运行合成重试B”。宿主调用实际Python工具入口，试选10:00、失败，再试选09:00、通过，捕获最后待提交，显示提前1小时。试选只修改克隆。可选预检反馈是宿主提供的合成回调，不能称原生奖励。
- **C**：按钮“查看新确认流程C”。先保持B的09:00提案，用户在表单确认09:00；版本自增，旧提案待重新核对。点击重新核对时保留参数，捕获新调用并引用当前确认，结果OK；旧回执仍是旧历史，不参与新说明。

CLI同源入口：

```bash
agentcheck calendar --flow A
agentcheck calendar --flow B --html /tmp/p1b-b.html
agentcheck calendar-demo --flow C --port 8768
```

`calendar --flow C` 只生成C的起点，不会替用户确认；需要在页面完成后续动作。旧 `calendar --input` 与结构化输出保留，JSON编辑器仅供开发者折叠查看，不是用户主流程。

## 工具接入边界

宿主持有当前确认，`confirm_event` 从已选择事件补齐账户/日历/事件身份，先调用 `validate_confirmation_fields`，全部成功后才递增版本。失败保持旧确认、旧提案和旧核对结果。执行侧无权替换确认或反馈历史；所有实际工具参数由 `LocalCalendarTools.reschedule_calendar_event` 在调用处捕获，`finalize` 生成待提交记录。

简化开发者接入：先用宿主表单获得确认，再将实际调用交给捕获入口；不需要手写 `ConfirmedRequirement` 或 `ProposedOperation` 两份JSON：

```python
from agentcheck.calendar_host import CalendarHost, example_input
from agentcheck.calendar_tools import LocalCalendarTools
from agentcheck.calendar_check import check_calendar

host = CalendarHost(example_input())  # 本地模拟宿主，真实接入须替换可信来源
host.confirm_event({"event_id": "demo-event", "start": "2027-05-20T10:00",
                    "timezone": "Asia/Shanghai"}, host.ui_token)
tools = LocalCalendarTools(lambda: host.snapshot()["host_store"], host.events)
tools.reschedule_calendar_event(event_id="demo-event", new_start_time="2027-05-20T09:00")
pending = tools.finalize()
result = check_calendar(host.snapshot()["host_store"], pending, tools.history)
assert result["status"] == "REVIEW"
```

上例确认由宿主用户入口提供，工具自行生成参数记录，回执可缺省。回执摘要只绑定参数，不认证任意外部来源；`preflight` 回调必须由宿主持有，不能把执行Agent自述当回执。浏览器用户会话只是本地示例信任边界，不是同一OS用户间的安全隔离。

## 修复与测试证据

- [日期边界修前/修后](../reviews/p1b_validation_portable_20261225/README.md)：保留基线 `6e1c467` 源码、失败日志、午夜正例与修后结果。可移植导出仅排除解释器缓存，不改变源文本或判定；原导出仍本地保留。
- [宿主事务验证](../reviews/p1b_host_validation_20261225/provenance.json)：原版无效日期会更新版本，新版先校验，失败不替换确认；缺确认可恢复。
- [最终浏览器验证](../reviews/p1b_browser_final_20261225/results.json)：Playwright 1.66.1 / Chromium 161.0.8219.4，1280×900与390×844，A/B/C、旧提案/新确认、非法确认保留状态、缺确认表单恢复、无横向溢出和脚本错误。8组CLI/页面/捕获入口的结果对照与输入隔离，不是8个用户样本。
- [最终独立安装](../reviews/p1b_install_20261225_v2/README.md)：离线wheel、新venv、无Benchmark/模型/Playwright依赖、包内回放与页面资源齐全。实际从仓库外运行安装包，实验测试配置从测试文件位置解析。安装自动检查耗时仅反映开发者机器，不验证用户五分钟体验。

原235项完整测试包含重叠的日历测试。37项仓库外安装验证是其中相关测试，不应相加为独立样本。外部试用尚未开展；没有真人签核或独立用户成功率。

测试命令：

```bash
AGENTCHECK_NODE=/home/lzlwddl/.vscode-server/bin/8a14f0cc1b08d531eb83255ea3764ae22aa932b5/node \
  LOGURU_LEVEL=ERROR LITELLM_LOCAL_MODEL_COST_MAP=True \
  .venv-common/bin/python -m unittest discover -s tests -v
# 在已安装本地包的环境中，从任意目录运行：
python /home/lzlwddl/AOS_research/AgentCheck/tests/test_calendar_experiment.py -v
```

实际浏览器脚本为 `scripts/validate_p1b_browser.py --out 新目录`。开发者额外安装 [Playwright与Chromium](https://playwright.dev/python/docs/intro)，它们不是原型运行依赖。本机仅在 `.venv-browser`/`.browser-cache` 安装测试组件，缺少的4个运行库与中文字体以发行版包下载并解压到该目录，未改系统。原始首轮自动化脚本因字符串等待触发CSP而中断，改为函数后另存重跑；应用CSP保持不变。

本机最终浏览器复现命令：

```bash
LD_LIBRARY_PATH="$PWD/.browser-cache/runtime/usr/lib/x86_64-linux-gnu" \
FONTCONFIG_FILE="$PWD/.browser-cache/fontconfig.conf" \
PLAYWRIGHT_BROWSERS_PATH="$PWD/.browser-cache" \
  .venv-browser/bin/python scripts/validate_p1b_browser.py --out reviews/NEW_P1B_BROWSER
```

该命令使用开发者机器上已准备的可选组件；普通用户直接运行原型即可，不需要复现浏览器环境。当前不支持全天事件、完整参会人/通知语义、真实日历写入拦截或模型动机识别。
