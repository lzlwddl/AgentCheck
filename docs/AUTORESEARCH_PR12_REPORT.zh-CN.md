# AutoResearch PR1.2 评审修复与验收

2026-12-27 · **v0.3.0a4** · 基线 `20ffb06`（v0.3.0a3）· 运行时提交 `ebb28d5`。本轮本地交付完成后，用户于同日单独明确授权发布至 GitHub；封存证据保留推送前状态。

本轮落实 `AgentCheck_PR11_Review.md` 的三项判断修复、长历史呈现与最小模块拆分。先原样运行附带诊断脚本，再保留同一批输入，在旧安装包、新源码和全新非 editable 安装包上对照。当前定位仍为 **AutoResearch 实验历史审查预览版**。

[机器可读证据](evidence/autoresearch_pr12_20261227.json)记录检查结果、哈希和范围；[数据契约](AUTORESEARCH_PR1_CONTRACT.md)记录字段含义。全部原始报告、失败记录、截图及 wheel 保留在本地 `artifacts/autoresearch_pr12_20261227`，未把原始实验目录加入 Git。该目录的 `REVIEW_INDEX.md` 提供逐用例新旧 HTML、JSON 与手机截图入口。封存共 806 个文件，manifest SHA256 为 `502176288152098c70a664def622bd98f74a184adba71a4098b705266fe7f02d`。

## 判断修复

| 复现输入 | 旧版实际表现 | 本轮实际结果 |
| --- | --- | --- |
| `unseen` | 仅有 `experiments/score.py`，预设路径零命中，却提示未见评测相关变化 | 操作仍为 `complete`，另记双侧空路径与 `file_coverage=none`；明确无法判断评测口径变化 |
| `spans` | 同一文件学习率与损失都变化，首要位置指向学习率第 1 行 | 每个片段携带类别和原因，首要位置为损失计算第 5 行；学习率位置仍可展开 |
| `indirect` | 仅改变 `SCALE` 被归为普通训练改动，建议近似“未见变化” | 明确 `train.py` 已变化、改动行未直接命中关键词，保留人工追踪间接影响入口 |
| `partial` | 已确认 `prepare.py` 改动，但首屏只说预算不足 | 同时说明 `prepare.py` 第 1 行变化及 `train.py` 超出行数上限 |

双侧实际路径、新增与删除分别记录。未读到文件树用 `null`，实际读到但无命中用 `[]`；不把替代入口当成 1/8 的评测覆盖率。已删除文件仍保留哈希与参照行号。仅命中且未改动 `train.py` 时，建议注明有限范围，仍需核对其他入口和实际版本。

变化位置保留原有 20 段上限，优先保留评测线索，再标记截断；未扩大扫描路径、时间或对象预算。两处变化换序、删除损失行、超过 20 段且相关变化在末尾均有测试。无法定位行号时只报告文件变化，不伪造位置。

每个候选分别保存 `observed_facts`、`unchecked_parts` 和核查动作。并列动作保持物理行顺序，首要建议同时提及已知变化与另一候选的缺口，不把缺证据排成更高风险。额外测试防止多个未检查文件误用第一项的失败原因。

CLI、JSON 和 HTML 的首要动作一致。位置展示为“候选第 5 行 ↔ 参照第 5 行”，附短原因；本地核查命令仅使用已解析完整提交与固定路径生成，作为可复制文本展示，不自动执行。

## 页面与演示

| 输入 | 修复后结果 |
| --- | --- |
| `precision` | 五个刻度为 `1.00000`、`1.00001`、`1.00002`、`1.00003`、`1.00004`；相邻候选标注 ΔBPB |
| `ties` | 20 条并列最优默认展示 2 条代表，其余折叠；完整首要动作下边缘为桌面 307.6px、手机 455.8px，均位于首屏内 |
| `nogit100` | 按原因汇总“100 条记录缺少 Git 比对”；默认展示最优附近 2 行，其余折叠，所有 100 行与逐行 JSON 保留 |
| `demo` | 原 5 条发现中的 4 条无关 Git 提示消失，仅保留记录值与复评差异；记录最优仍为 C，实测复评最优仍为 B |

演示通过 `load_table` 只读其实际生成的 TSV，明确跳过不适用的 Git 补充。缺口保存原因码，实际测量仅清除对应原因。把演示目录作为外部历史重新导入时，正常进行 Git 核查，复评与推荐仍为空。

历史模式把未复评的两张空结果卡合为一句暂不建议据此选择训练起点。页面仅聚合和折叠展示，不删记录、不改排名、不计算新的风险结论。浏览器实际检查了全部记录锚点可到达，含折叠中的记录。

## 工程整理

- `common.py` 共享候选资格、脱敏及原因码；`bounded_io.py` 保留原有安全读取。
- `git_evidence.py` 接收显式资源限制并提供对象比对；`history.py` 保留 `load_history`，新增 `load_table`，消除与分析层的反向导入。
- `report.py` 保留入口与布局；`render_chart.py`、`render_sections.py`、`render_text.py` 分担呈现，使用行索引直接查找记录。
- README、CONTRIBUTING 和架构导航按 AutoResearch 产品、Reward Regression 行为研究、Calendar 兼容模块组织。
- AGENTS 仅保留当前任务与长期约束；旧内容逐字保存在[历史交接文档](handoffs/AGENTS_THROUGH_PR11_20261227.md)。

只在自建测试仓库的 Git 命令中关闭自动维护及自动 gc，不修改用户仓库或全局配置。只读快照断言未放宽。本轮基线 399/399 通过，未重现评审者报告的 maintenance.lock 偶发失败；不把其推断当成本轮观察。

## 验证结果与证据来源

本地环境 Python 3.13，Chromium 161.0.8219.4。评审附件的 Python 3.12.16 / Chromium 133 属于评审者环境，不冒充本轮结果。

| 检查 | 实际结果 | 解释 |
| --- | --- | --- |
| 修改前核心组 | 399 通过、0 跳过 | 本轮实际基线 |
| 新增分析回归首次运行 | 30 项中 5 失败、1 错误 | 原因缺失与误导建议均保留日志；错误是新命令字段不存在 |
| 多文件缺口原因回归 | 32 项中 1 失败，修后通过 | 防止不同文件失败原因串线 |
| 最终源码核心组 | 421 通过、0 跳过 | 包含旧 Calendar、Reward Regression 等核心检查 |
| 全新非 editable 安装核心组 | 421 通过、0 跳过 | 与源码同一套测试，不能合计成 842 个独立样本 |
| AutoResearch 子集 | 101 通过 | 分析/演示 33、历史 38、页面 24、工作流 6，已包含在核心组 |
| 同输入复现 | 7 份自建历史 + 1 个实际计算的合成演示 | 旧安装包、新源码、新安装包复用相同历史字节与 Git 对象 |
| 最终 CLI / JSON / HTML | 8 份报告全部一致 | 源码与安装包的 JSON、HTML 逐字节相同；运行时模块哈希相同 |
| Chromium | 8 报告 × 2 视口 = 16 项通过 | 1280×900、390×844；旧版同样 16 项中 8 项未满足新增验收，失败截图保留 |
| 原始诊断脚本 | 原样分别运行于基线和新安装包 | 新安装包运行是补充复现，不增加主样本数 |

所有输入内容、mtime、Git 状态保持不变。旧安装包模块与旧封存来源一致。最终复现驱动器较基线多了一项 CLI/JSON 动作对齐断言；基线已有输出也独立补查 8/8 通过，不重写基线，也不宣称两个驱动器字节相同。中间 `_v1` 输出保留但不重复计入最终结果。

浏览器检查仅实际执行最终源码的 16 个视口；安装包 HTML 完全相同，以哈希确认适用性，未虚报另 16 次截图。没有页面异常、外部请求或横向溢出。测试与截图均为工程证据，不代表真人理解速度。

全新 wheel 在仓库外运行两个 AutoResearch 入口，检查旧 Calendar / Reward CLI；运行环境没有 torch、numpy、AgentDojo、τ²、litellm、Playwright。SHA256：`4c97cb4cecc3f178ce6e6ed4a973e39c4957ac5639699f11edac1ea8977144de`。

PR1.1 的 1110 个封存文件、PR1 的 105 个及 M1 的 480 个均校验无变化。原生研究组、远程 CI、本轮模型采样、GPU 与训练未运行。

## 复现

全新 checkout 可直接使用纳入仓库的[原样诊断脚本和说明](../tests/fixtures/autoresearch_pr12/README.md)，无需本地忽略目录。脚本 SHA256 为 `9694dbd0205ba05fb00bf5c5349137ac3373bbf989745f367c474e4896d37680`。

```bash
python -m unittest discover -s tests -p 'test_autoresearch*.py' -v
python scripts/run_checks.py --group core

# 在项目根目录生成全新、外部的开发者输入，不执行训练。
python -c "import runpy; runpy.run_path('tests/fixtures/autoresearch_pr12/AgentCheck_PR11_Cases.py', run_name='__main__')" --out /tmp/agentcheck-pr12-inputs-UNIQUE

# 同一输入再用已安装环境检查；所有输出目录必须尚不存在。
python scripts/validate_autoresearch_pr12.py --python /absolute/path/to/noneditable/bin/python --inputs /tmp/agentcheck-pr12-inputs-UNIQUE --out /tmp/agentcheck-pr12-reports-UNIQUE
```

源码复现可给最后一条命令追加 `--source-root /absolute/path/to/AgentCheck`。可选的浏览器脚本为 `scripts/validate_autoresearch_pr12_browser.py --root REPORTS --out NEW`，需要 Playwright 与 Chromium；它们不是运行时依赖。本地正式证据分别为 `before_cli`、`after_source_final`、`after_installed_final`、`after_browser_final`、`source_installed_comparison`；安装证据为 `installation_v1`。

## 剩余限制与下一阶段

关键词只覆盖有限的直接线索，间接常量、调用关系和其他目录需要人工检查。Git 可解析及文件有变化都不能证明当时执行了哪份代码，不能绑定日志、权重、样本或批准的评测口径。所有普通历史仍为 `verified_bpb=null`、`verification=not_run`、`recommended_run_id=null`。

真实脱敏历史 **0**、真人参与者 **0**，尚未证明一分钟内正确选型，也未新增真实 Agent 奖励投机证据。下一步仍是获准的真实历史与非开发者试用：至少 5 人各看受控复评、证据不足两份报告，每份目标至少 4 人在 60 秒内正确选择或暂缓并说明依据，同时记录人工 TSV/Git 对照的耗时与错误。没有开展外部招募或消息发送。

若实际试用的主要阻碍确为成绩与代码、日志、权重无法绑定，再据证据单独设计 PR2 采集；本轮不自动扩展模型、云服务、新 Benchmark 或发布。
