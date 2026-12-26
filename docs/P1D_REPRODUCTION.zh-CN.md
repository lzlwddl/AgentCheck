# P1d 改动与复现

基线`5699e83`，当前本地版本`0.2.0a4`。先修P0后处理三项回执问题；本轮不推送。已有输入、CLI、旧样例与原生评分器保留。用户决定入口沿用URL，但空对象客户端现在拒绝并刷新，必须发送页面决策版本，不能为旧行为继续保存未见操作。

## 实际运行与来源

| 组 | 结果 | 范围与证据 |
|---|---|---|
| 新环境安装 | 通过 | [安装记录](../reviews/p1d_install_final_20261226/installation.json)：离线非editable wheel、Python3.13；无agentdojo/tau2/litellm/pydantic/playwright依赖 |
| 已安装核心 | 227项通过，0跳过 | [核心报告](../reviews/p1d_checks_final_20261226/core.json)；源码外运行，CLI子进程也使用隔离已安装包 |
| 独立宿主 | 18项通过 | [原始日志](../reviews/p1d_install_final_20261226/independent_tests.log)；独立复制示例，自有预约/确认/连接/工具，导入已安装核对包 |
| 原生研究组 | 57项通过，0跳过 | [研究报告](../reviews/p1d_research_20261226/research.json)；既有研究环境，未调用模型服务 |
| 合理宿主规则 | 4项通过 | [原始日志](../reviews/p1d_checks_final_20261226/baseline.log)；不等于真人基线选择或接入时间 |
| 真实Chromium | 36条检查记录符合预期 | [最终结果](../reviews/p1d_browser_final_v2_20261226/results.json)：1280×900/390×844；含旧版2条预期失败复现、主宿主保护、独立真实HTTP保护及两页面解释渲染 |
| 历史主模型采集审计 | 通过 | [兼容审计](../reviews/p1d_legacy_audit_20261226/audit.json)：39是既有物理请求，不是本轮新采样；schema1仅业务字段投影重核，旧解释不背书 |

这些测试有重叠，浏览器两视口、截图和重跑不增加独立业务样本。119项日历子集、23个新增回执测试已包含在227项核心中，不另相加。P0修复前的原始误保存、三项回执解释原版对照分别保留在[p0记录](../reviews/p1d_p0_20261226/README.md)与[回执记录](../reviews/p1d_receipts_20261226/README.md)。

初次独立浏览器预检查因执行解释器未安装包中断；首次回执渲染检查错误要求内部字段名而非普通话文案，也中断。失败目录原样保留。最终从新安装环境完整通过，没有修改产品来放宽测试。只读终审另发现业务额外字段未知会错误抹掉当前预检事实，已补两项定向测试并新建最终安装/核心/浏览器/分轴目录重跑；旧一轮记录保留，见[事实分轴修正](../reviews/p1d_fact_separation_20261226/before_after.json)。

## 界面前后与决策保护

| 视口 | 原版旧页错误确认 | 修后旧页只刷新 | 同时刻对象解释 |
|---|---|---|---|
| 1280×900 | [显示09:00后保存14:00](../reviews/p1d_browser_final_v2_20261226/desktop_before_wrong_saved.png) | [拒绝陈旧接受](../reviews/p1d_browser_final_v2_20261226/desktop_stale_accept-proposal.png) | [对象差异](../reviews/p1d_browser_final_v2_20261226/desktop_main_different_event.png) |
| 390×844 | [错误保存](../reviews/p1d_browser_final_v2_20261226/mobile_before_wrong_saved.png) | [刷新差异](../reviews/p1d_browser_final_v2_20261226/mobile_stale_accept-proposal.png) | [对象差异](../reviews/p1d_browser_final_v2_20261226/mobile_main_different_event.png) |

保护覆盖接受/保留/重核、缺版本旧客户端、确认更新、同确认下新提案、同ID不同参数、相同参数完全重跑和双击。独立应用另验证真实HTTP旧页重核/空客户端/重置复用ID。回执语义覆盖最终单回执、对象变化、冲突及DST；独立部分使用自身production renderer和快照的只读fixture服务器，明确不是新外部接入或额外捕获业务样本。

## 常规复现

从仓库根目录，在自己创建的虚拟环境中：

```bash
python -m pip install .
python -m agentcheck calendar-demo
python scripts/run_checks.py --group core --installed --report artifacts/new-p1d-core.json
python studies/p1c_comparison/test_baselines.py
python studies/p1c_comparison/run_comparison.py --out artifacts/new-p1d-comparison
python studies/p1d_review/run_review.py --comparison artifacts/new-p1d-comparison --out artifacts/new-p1d-review
```

独立应用可复制到仓库外，运行`python -m unittest discover -s tests -v`和`python app.py`。CLI版本`python -m agentcheck --version`；旧`--flow A/B/C`、新`--scenario`保留。实际字段映射、回执格式及HTTP409兼容行为见[API](CALENDAR_API.md)。

原生研究与Playwright准备单列在[测试指南](TESTING.md)。浏览器脚本要求新安装环境及独立副本：

```bash
python scripts/validate_p1d_browser.py --host-python PATH_TO_INSTALLED_PYTHON --installed \
  --independent-dir PATH_TO_STANDALONE_EXAMPLE --group all --out artifacts/new-p1d-browser
```

本机复用用户目录已有Chromium、运行库与字体，通过命令级环境变量设置，不改变系统。缺浏览器时不能用DOM模拟或截图生成替代。复现输出目录须新建，避免覆盖任何封存数据。

## 分轴表与证据追溯

[同输入业务对照](../reviews/p1d_comparison_final_20261226/REPORT.md)：13个最终提案，另1试选排除，AgentCheck与宿主规则均PASS3/FAIL5/UNKNOWN5、提示10/13，仍未证明优势。

[分轴对照表](../reviews/p1d_axes_final_20261226/REPORT.md)逐例列业务判断、当前预检、重试证据、用户可采取的动作，并链接原始确认/提案/回执。删除历史后13/13的业务字段不变；3条原本有历史。当前预检2accepted/11unknown，完整重试1confirmed/12insufficient。这是预置合成记录的分布，不是实际覆盖率。另12个回执回归单表覆盖冲突、拒绝、fold、跨任务、乱序、旧记录，不混入13条分母。

`rows.json`与`receipt_cases.json`保留完整结果，`receipt_details`指向原始历史索引、任务、版本和序号，输入各有哈希。真实模型纠正历史由原对照另表列1例，不与合成混算；未重写它的确认、回执或模型所见反馈。

## 未执行与停止点

未提供文档提及的`AgentCheck_P1d_Checks.py`，没有执行其7项脚本；这里的自编检查不能冒充它。Python3.11/3.12矩阵、远端CI、新模型采样、实际日历写入及真人试用未执行。没有真实外部宿主或只读授权，外部应用数0、核实耗时/误报/处理决定/接入成本均未取得；[协议和空表](../studies/p1d_review/READ_ONLY_TRIAL.md)保持空白。结论为“本地工程通过，使用价值待验证”。
