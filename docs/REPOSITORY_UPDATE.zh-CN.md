# 仓库指南与补丁采用记录

基于已发布的`26e2c10`，按用户要求先提交文档，再审阅并应用结构补丁。版本保持`0.2.0a4`：本轮调整组织方式，没有改变日历判定协议或增加业务能力。该次整理随后经单独授权发布于`fd8d53b`；本文保留当时的验证结果。后续0.2.0a5重核修复见[本轮报告](RECHECK_REVIEW_FD8D53B.zh-CN.md)。

- `929fd3e`：采用`01-docs.patch`，重写首页，新增[架构说明](ARCHITECTURE.md)与[贡献指南](../CONTRIBUTING.md)。从10:00与09:00的偏差进入演示、Python调用和代码入口。
- `a0529fd`：独立审阅后采用`02-structure.patch`。`calendar_check.py`保留公开入口；时间/身份/版本规则放入`_calendar/rules.py`，回执放入`_calendar/receipts.py`；日历和研究命令分别在`commands/`注册与处理。

公开的`from agentcheck.calendar_check import check_calendar`及现有宿主使用的兼容导入保持可用。日期、DST、业务优先级、回执冲突、决策版本保护均不改语义。日历命令不再提前加载研究执行器、指标或变异模块。帮助文字和命令展示顺序有计划内调整，参数与执行行为保持兼容。

## 实际验证

| 检查 | 本轮结果与证据 |
|---|---|
| 补丁完整性 | 在隔离基线依次应用两补丁，827个预期文件与工作树逐字节一致；此后另加本轮交接说明与验证证据。[记录](../reviews/repository_kit_20261226/tree_equivalence.json) |
| 判定搬迁 | 原13个函数与拆分后13个函数AST完全一致。[记录](../reviews/repository_kit_20261226/function_ast_equivalence.json) |
| 源码核心 | 231项通过，0跳过。[报告](../reviews/repository_kit_20261226/source_core.json) |
| 新安装包核心 | Python3.13离线非editable安装，231项通过，0跳过；包含新子包，未安装Benchmark/模型/Playwright依赖。[安装](../reviews/repository_install_20261226/installation.json) · [核心报告](../reviews/repository_kit_20261226/installed_core.json) |
| 独立应用与参考规则 | 复制到仓库外的自有预约应用18项通过，参考规则4项通过；不是外部开发者接入证明 |
| 原生研究组 | 既有研究环境57项通过，0跳过。[报告](../reviews/repository_kit_20261226/native_research.json)；只运行集成测试，没有采样模型或重跑整个研究语料 |
| 固定输入等价 | 13条最终提案、12条回执回归、16条旧样例的完整返回结构一致，输入未改动。[记录](../reviews/repository_kit_20261226/fixed_input_equivalence.json)；这41个工程输入不构成新业务样本 |
| CLI | 两版11个子命令帮助均可打开；mock分发退出码一致，旧`_instant`导入可用；新日历进程未加载研究运行模块。[记录](../reviews/repository_cli_final_20261226/cli_checks.json) |
| 真实Chromium | 原36条检查符合预期，含2条旧缺陷预期复现。[结果](../reviews/repository_browser_20261226/results.json) |
| 首页操作 | 桌面接受09:00后`REVIEW→UNKNOWN→OK`，移动端保留10:00后`PAUSED`，原要求/09:00参数符合预期。[结果与独立driver](../reviews/repository_readme_flows_20261226/results.json) |

测试有重叠，不将源码/安装包重复运行、截图或两个视口相加为用户数量。没有外部用户试用或新实验结论。本轮新增4个包边界测试，因此核心由227变为231；研究组、独立宿主和规则测试分列。

第一次默认环境启动因禁止监听套接字中断，随后用获准的127.0.0.1回环验证。CLI退出码验证最初错误地在旧CLI已绑定函数后mock运行器，已保留该阶段，改为在各版本实际调用点mock后通过。两者均为验证环境/脚本问题，没有改变产品或降低验收标准。封存的P1a–P1d数据均保持原样。

## 复现入口

从仓库根目录使用Python3.11+及可用IANA时区数据：

```bash
python -m agentcheck calendar-demo
python scripts/run_checks.py --group core
python -m pip install .
python scripts/run_checks.py --group core --installed --report artifacts/new-structure-core.json
```

研究依赖、可选Node和真实浏览器准备见[测试指南](TESTING.md)。新包中应能导入`agentcheck._calendar.rules`、`agentcheck._calendar.receipts`及两个`agentcheck.commands`模块。边界测试会在隔离子进程验证日历命令未导入研究运行器。未来模型采集的源码快照与证据导出也已纳入拆分模块，不回写历史快照。

本轮未运行Python3.11/3.12矩阵或远端CI，未新增模型、真实日历写入或任务域，也未取得外部开发者反馈。下一轮仍需由没读过研发报告的开发者接入已有预约流程，观察能否找到确认来源、捕获实际参数，以及解释无历史时的时间差异。首次卡点应来自真实观察，不能用本轮代理检查代填。
