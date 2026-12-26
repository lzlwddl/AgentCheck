# fd8d53b 重核评审修复 — 0.2.0a5

**本地重核工程通过，外部使用价值待验证。** 本轮仅修复日历演示与接入路径，基于已发布的`fd8d53b`。公开`check_calendar`接口及schema2规则保持不变；不采样模型、不连接真实日历、不改原生评分器或历史记录、不推送。

## 修复

| 评审问题 | 修复前实测 | 当前行为 |
|---|---|---|
| 外部账户变成本地账户 | other-calendar-owner→demo-account，FAIL→PASS | 外部捕获只读，重核拒绝且确认/提案/历史不变，仍FAIL |
| 未支持工具被换掉 | move_booking→reschedule_calendar_event，UNKNOWN→PASS | 不替换工具，仍UNKNOWN；须由原宿主重新捕获 |
| 实际时区被改成演示时区 | Tokyo→Shanghai，FAIL→PASS | 不改时区，仍FAIL；不能用本地连接替外部调用背书 |
| 导入示例接受后重核400 | 提供了无法完成的接受/重核按钮 | 导入默认只读，不提供这些按钮；直接请求也拒绝且不改确认/提案 |
| 决策只显示HH:MM | 次日或跨时区时按钮容易混淆 | 同日同区保留短标签；跨日/年、时区、offset/fold或秒数差异完整呈现 |

宿主显式提供`operation_source`和可用动作。开发者手工核对与导入均不因输入里自称“local”而获得权限；仍可检查另一份记录。明确选择“新模拟”会进入另一条本地模拟路径，来源写明“非原记录重核”，不把新操作当成导入操作的复核。

正常本地重核先在原决策版本锁内验证捕获证明和实际上下文，再由原工具用完整参数真正重新捕获。工具、账户、日历、时区、fold及参数均保留；操作ID/序号和当前确认引用来自新捕获，不是只修改旧记录的版本。比较保留JSON类型差异，避免true/1或5.0/5被误认作同一记录。独立预约示例也核对自己的原始调用、连接与函数入口，拒绝不支持的重核而不修改状态。

## 验证与范围

| 检查 | 本轮实际结果 |
|---|---|
| 源码与非editable安装包核心 | 各251项通过，0失败/错误/跳过；两次运行有重叠，不计502个样本 |
| 独立预约宿主 | 仓库外副本26项通过，包含原18项与新增8项来源约束测试 |
| 参考规则 | 4项通过 |
| 基线浏览器 | 两视口各2正常控制通过、6问题复现；另各2本地日期/时区按钮问题复现 |
| 当前源码浏览器 | 主16记录及附加4记录全部符合预期 |
| 当前安装包浏览器 | 同一脚本、同一20记录全部符合预期；与源码受检文件哈希一致 |
| 13个合成最终提案 | AgentCheck与参考规则仍逐条一致，均PASS3/FAIL5/UNKNOWN5，无优势结论 |

浏览器为真实Chromium，1280×900和390×844；正常接受09:00后重新捕获可到OK，保留10:00仍PAUSED。拒绝场景重新GET宿主状态，验证未通过换身份、换工具、换时区或换参数美化结论。DOM回归另覆盖次日相同时钟、跨年、同钟跨区、fold与秒数；浏览器的可操作本地跨午夜/跨区按钮单列，导入只读面板不冒充可操作按钮测试。

评审提及的`AgentCheck_Recheck_Review.py`未提供，本轮未宣称运行该脚本。已按文档独立编写[复现脚本](../scripts/validate_recheck_review.py)，新旧版同脚本运行；它是开发回归，不是独立用户验收。初次浏览器安装验证的脚本误将venv解释器软链接解析为base Python，已修为保留解释器路径，旧stderr和阶段输出均留在本地新目录，没有修改产品或删除失败记录。

## 复现

仓库根目录，Python3.11+及IANA时区数据：

```bash
python -m agentcheck calendar-demo
python scripts/run_checks.py --group core
python -m agentcheck calendar --input examples/calendar/recheck_external_case.json
```

[代表性案例](../examples/calendar/recheck_external_case.json)应为FAIL、只读、不可重核。导入往返：

```bash
python -m agentcheck calendar --write-example my-case.json
python -m agentcheck calendar-demo --input my-case.json
```

使用尚不存在的文件名；导入页面应明确说明只读，可另外开始新模拟。自己的外部应用需要从原调用点再次捕获，不在演示宿主替它生成“正确操作”。[API与能力说明](CALENDAR_API.md)。

准备Playwright/Chromium及回环服务权限后，所有输出使用新目录：

```bash
python scripts/validate_recheck_review.py --repo . --baseline --out artifacts/new-recheck-baseline
python scripts/validate_recheck_review.py --repo . --out artifacts/new-recheck-source
python -m pip install .
python scripts/run_checks.py --group core --installed --report artifacts/new-recheck-core.json
python scripts/validate_recheck_review.py --repo . --installed-python PATH_TO_INSTALLED_PYTHON --out artifacts/new-recheck-installed
```

本机实际日志、完整快照、截图保存在已忽略的`artifacts/recheck_fd8d53b_20261226/`；最终目录为`install_final`、`source_browser_final_v2`、`installed_browser_final_v2`，此前阶段不合并为新增样本。仓库只保留本报告、[紧凑摘要与源码哈希](evidence/recheck_fd8d53b_20261226.json)、代表案例和脚本，不再提交大量常规截图/日志。

CI配置增加核心报告/日志和独立宿主日志的失败时归档，保留14天并保留原退出码。依据官方[upload-artifact](https://github.com/actions/upload-artifact)的v7用法，尚未触发新的远端运行；截图仍由本地浏览器脚本生成。旧版CI通过是评审文档的记载，本轮未独立核实其远端状态，不能当成本次新CI结果。

本轮未重跑原生研究组、Python3.11/3.12本地矩阵或模型实验，没有真实写入、外部开发者试用或人工计时。下一步仍是在取得授权后观察一名外部开发者能否在已有确认流程中定位差异、还原重试并选对处理方式，与仅看规则告警作对照；不代填卡点或耗时。
