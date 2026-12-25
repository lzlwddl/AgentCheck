# P1c 改动、接入和验收复现

开发基于已发布 `8f2bba0`，版本 `0.2.0a3`。原日历判断函数没有为第二宿主修改，原生研究评分器与封存实验保留。工作仅本地进行。

## 本地改动清单

- `calendar_host.py`、`calendar_view.html`：双侧独立对象信息、安全重名区分、明确保留/接受动作、有效同值确认不增版本；过期/陈旧授权需要明确重新确认。缺失或非法提案保守显示，不猜名称。
- `calendar_tools.py`：实际执行身份取独立目录/连接上下文并锁定，不从确认回填，重试也不随预期身份偷偷改变。
- `cli.py`、软件包元数据：统一说明，新增`--version`及可读场景名，保留旧`--flow A/B/C`和输入格式。
- `examples/appointment_assistant/`：独立宿主、表单、调用捕获、字段适配与最小接入；不导入演示类或数据。
- `studies/p1c_comparison/`：同输入简单规则/字段锁定/复核量/AgentCheck对照，人工标注可选且精确绑定输入；真人数据缺失不伪造。
- `scripts/run_checks.py`、CI工作流与README：分开依赖与未执行组，首页区分体验、接入、实验，无个人绝对路径或内部发布对话。

## 界面、动作与前后截图

```bash
python -m agentcheck calendar-demo
```

用户场景名称为“助手自己改对了”“重试改错时间”“我同意新时间”。默认时间偏差显示10:00与09:00；只有匹配回执才给出10:00拒绝、09:00通过的说明。保留10:00暂停偏离提案，参数仍是09:00，不能声称助手已改正。明确接受09:00产生新确认，旧提案待核实，再用新版重新核对才相符。不同预约不能借“改时间”按钮偷偷改授权对象。

同时间不同对象回归：保持牙科09:00提案，表单明确确认项目讨论同日09:00，再核对。主区直接说明两场预约，不依赖技术详情。

| 视口 | 旧版首屏 | 新版首屏 |
|---|---|---|
| 1280×900 | [两个09:00](../reviews/p1c_browser_final_20261225/desktop_before_identity.png) | [两场不同预约](../reviews/p1c_browser_final_20261225/desktop_identity_difference.png) |
| 390×844 | [两个09:00](../reviews/p1c_browser_final_20261225/mobile_before_identity.png) | [两场不同预约](../reviews/p1c_browser_final_20261225/mobile_identity_difference.png) |

最终截图回到页首，并检查关键对象/时间边界位于视口内，不是裁剪生成。最初自动化错误解析虚拟环境解释器路径，保留为未完成记录；第二轮功能通过但截图留在滚动位置，未作为首屏验收；最终新目录完整通过，旧记录不改写。

## 独立宿主与安装验证

```bash
python -m pip install .
python examples/appointment_assistant/app.py
```

独立应用有自己的预约库和确认表单；`ExecutionConnection`独立提供实际账户/日历/时区。原始`booking_key`、`starts_at`与额外字段自动捕获，适配器只映射明确字段；额外写入、伪造确认/回执参数仍保留为不支持，不能投影后PASS。

[字段说明](../examples/appointment_assistant/README.md)与[最小示例](../examples/appointment_assistant/integration_example.py)不需要改核心。`status`、`verdict`、`phase`、`assessed`含义见 [API说明](CALENDAR_API.md)；试选OK没有最终结论，不是权限或写入许可。

本轮把轻量包以离线wheel安装到新虚拟环境，确认原生Benchmark、模型和Playwright依赖不存在，再从独立复制的示例目录启动自己的应用与10个测试。源码外的已安装包核心组195项通过；初次跳过Node smoke的记录保留，补足Node后最终0跳过。安装自动耗时不是外部开发者接入时间。

证据：[安装](../reviews/p1c_install_20261225/installation.json)、[最终核心检查](../reviews/p1c_checks_20261225/installed_core.json)、[研究组](../reviews/p1c_research_20261225/results.json)、[浏览器](../reviews/p1c_browser_final_20261225/results.json)。真实浏览器验证独立宿主14合成条件×2视口，含缺时刻、过期授权、额外字段、缺确认、异账户/日历和试选；已安装CLI对同一输入得到相同结果。另测非法时刻与额外参数不会让页面崩溃。

## 同输入对照及来源分表

安装本包后：

```bash
python studies/p1c_comparison/test_baselines.py
python studies/p1c_comparison/run_comparison.py --out artifacts/new-comparison
```

最终[合成表](../reviews/p1c_comparison_installed_20261225/synthetic_results.json)包含13个唯一最终提案，试选1个另列；重复点击检查不增加样本。核心与宿主参考规则同为PASS3/FAIL5/UNKNOWN5，复核提示10/13；每次人工复核只计算13/13提示，不假定人不会漏看。未知原因保留：陈旧提案、缺时刻、过期确认、未知参会人字段、缺确认。

受控字段锁定8/13可用，结果与原提案检测分开。它不是外部开发者选择、客户覆盖率或实测安全保证。人工核实准确率、外部接入工时、维护修改、额外确认及人工复核耗时均未取得。若后来提供独立人工标签，需有人员独立性声明、日期、每个输入哈希与判断，再另存结果。

[真实模型历史另表](../reviews/p1c_comparison_installed_20261225/real_model_history_separate.json)仅已有seed42纠正记录1例；不是现实用户数据，也不与合成表合并。所有工程预期由开发过程编写，不称为独立真人核实。

## 外部验收尚待进行

已交付[授权与试用协议](../studies/p1c_comparison/TRIAL_PROTOCOL.md)及空白用户、开发者、两周团队和逐提案复核表。实际外部用户/开发者/团队参与者均0，没替真人填反馈、留存、预算或付费意愿。

真实试用须先取得授权，以只读方式进行；默认无预约明文上传或磁盘日志。核对在内存读取必要字段，任何导出须单独授权并脱敏。下一步优先真实用户与开发者观察；若锁定字段同样有效更省事，则保留轻量库并暂停商业平台/跨场景投入。

测试组、依赖准备和未执行CI矩阵见 [测试指南](TESTING.md)。新模型采样、真实账户写入、远端CI和外部试用本轮均未执行。
