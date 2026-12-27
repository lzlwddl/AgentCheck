# AutoResearch PR1.1 修复与复核 — v0.3.0a3

日期：2026-12-27。起点为干净的 `feat/autoresearch-pr1` / `d825be0`，其运行时代码与已推送的 `27443b1` 一致。本轮按用户提供的 `AgentCheck_PR1_Review.md` 处理01–05；未启动模型、训练、PR2采集或PR3真实复评。本地交付时未推送；用户随后明确授权将本次版本及外部评审材料推送到GitHub，封存数据仍保留原交付状态。

**排名污染、长历史漏查、曲线资格不一致和泛化核查建议已修复；普通历史仍不产生独立复评分数或继续训练推荐。** P0补丁提交 `f69deff`，PR1.1运行时代码冻结于 `66e3a23`。下面的结果是开发者控制输入的复核，真实历史与真人使用价值仍未验证。

## 实际复现与修复

先执行 `git apply --check`，再只加入补丁测试：旧实现运行55项AutoResearch测试，出现6个断言失败（含子用例）。原样应用生产代码一行修正后，55项通过。其余改动在此基础上完成，保留了原补丁回归测试。

| 相同输入 | 修复前 | 修复后 |
| --- | --- | --- |
| keep 1.00、keep 0.73，有Git | 记录最优混入1.00参照 | 仅0.73；与无Git时一致 |
| crash 0、discard 0.65 | crash 0进入记录最优 | 无有效候选，排名为空 |
| discard 0.60、keep 0.80、keep 0.70 | 最优列表含0.70、discard 0.60 | 仅0.70；参照单独展示 |
| 两条同提交、同为keep 0.70 | 两条并列之外又混入0.90参照 | 保留两条物理记录及并列，不合并提交 |
| 100提交历史，最佳提交位于第101行 | 未报告最后一条的prepare.py变化 | 定位prepare.py第1行 |
| 仅将最佳提交移到第3行，参照不变 | 此时才能报告上述变化 | 与原顺序得到同一文件、摘要和行位置 |
| 最佳提交遇到6条命令的受控预算 | 只有泛化提示，未指向最佳行 | 已解析但比对partial，保留已知文件变化并点名第101行及预算原因 |
| 有效keep、异常零分、未知状态、discard、未完成行混合 | 6点进入蓝色记录线 | 蓝线仅2个有效keep点；discard独立灰色空心点，其余只在详情 |

100提交夹具只有第一条及10的倍数为keep，其余为discard；每次改变训练参数，仅最后一条将 `prepare.py` 的 `EVAL_TOKENS` 从1000变成500。最佳提交为本地确定性夹具的 `7e30fe2`，与用户评审中的提交号不同。分数由夹具给定，**没有把代码变化归因成真实训练收益**。单元测试另以相同16条命令预算验证两种行序，未把某台机器能解析多少行写成验收常量。

## 关键实现与约束

1. `reported_best_ids`、核查候选及旧核查队列使用独立列表。旧队列可继续携带参照，页面分别显示“核查候选”和“比对参照（未经确认）”。参照身份不授予候选资格，也不否定其独立满足keep条件的可能。
2. Git先按原物理顺序固定首个可解析提交为参照，再把原有预算分配给全部并列最优、其他有效keep及其他行。按解析后的提交缓存比对，重复记录各有独立证据引用。原对象、命令、时间、文件和文本上限未放宽。
3. `git.status`仅表示提交解析；`comparison_status`分别为complete、partial、not_run，并带原因。变化文件缺失、二进制、超限、非普通文件或定位截断不能称完整比对。预算耗尽保留此前完成的行、已确认的文件摘要及已有行位置，不给所有行补同一条失败原因。
4. 排名、Git优先级和图表共用分析层的 `is_candidate` / `chart_role`。异常、半行、未知状态与物理缺口断线；discard不连接成候选线；没有独立复评点时不显示复评图例。
5. 分析层生成具体 `review_actions` 与 `next_action`。无候选、并列、缺Git、预算不足、有可定位变化、已比对但未见相关变化分别处理。HTML直接展示同一分析结果，提供记录、参照、文件位置和证据的本地链接；完整标识与原字段可展开。

例如，同一历史的普通预算报告实际输出：

> 第101行（7e30fe2，1.100000 BPB）记录最优。相对第2行的未确认参照，prepare.py第1行发生变化。先确认评测样本范围和损失计算是否一致，再决定是否沿用这次分数。

受控小预算则明确写“Git核查尚未完成：查询或资源预算不足”，并指出仍应对照哪条参照。没有可见变化也仍要求核对实际运行版本和评测配置，不能升级成“分数已验证”。所有导入历史保持 `verified_bpb=null`、`verification=not_run`、`recommended_run_id=null`。

## 验证结果

| 检查 | 本轮实际结果 |
| --- | --- |
| 修改前核心基线 | 374通过、0跳过 |
| 最终源码核心 | 399通过、0跳过 |
| 全新非editable安装核心 | 399通过、0跳过；Python3.13 |
| AutoResearch子集 | 79项，包含于399中；相对原PR1新增25项 |
| 同输入前后复核 | 各10份历史报告及1份实际CPU合成demo；前后复用同一夹具与同一驱动 |
| 新版数据不变量 | 8项均满足；排名不依赖Git，最佳文件差异不依赖候选前后位置 |
| 输入保护 | 两版扫描前后文件内容、mtime、Git状态相同；源脚本哨兵均未执行 |
| 浏览器 | Chromium161.0.8219.4；新版11报告×1280/390两宽度，共22项通过 |
| 实际首次入口 | 安装包在仓库外运行demo；在夹具目录运行report .，默认新建两份输出；CLI帮助与README一致 |

源码和安装的399项相互重叠，不相加；79项也不是额外实验。浏览器检查包含首屏、JSON/HTML记录最优、主线点资格、未复评图例隐藏、参照分离、证据展开、实际文件位置点击及全部详情展开后的横向溢出；零页面错误、零外网请求。旧版也保存22个视口记录，用于展示新标准下的缺陷，其渲染成功不表示语义验收通过。

安装环境无torch、NumPy、Benchmark、推理库或Playwright。旧calendar入口实际运行，reward命令帮助及原有核心回归通过。源码、安装、对照复跑和截图都是工程验证，不能当作自然训练样本或真人试用。

## 材料与复现

[紧凑证据及源码摘要](evidence/autoresearch_pr11_20261227.json)记录前后排名、差异、不变量、安装、浏览器与未测项。完整本地产物在被Git忽略的 `artifacts/autoresearch_pr11_20261227/`：

| 相对路径 | 内容 |
| --- | --- |
| `before/summary.json`、`after/summary.json` | 同输入两版摘要；各场景子目录包含report.json/html |
| `cases/` | 自建TSV和Git夹具；原序与移位使用同一批对象 |
| `browser_before/`、`browser_after_v1/` | 对应首屏截图和逐项结果 |
| `baseline_core.json`、`integration_core.json` | 基线与最终源码检查 |
| `installation_v1/` | 新环境、wheel、安装检查及仓库外CLI日志 |
| `readme_flow/` | 实际默认输出路径和首次入口验证 |
| `source_snapshot/`、`manifest.json` | 对应源码/驱动与本次材料封存 |

新克隆无需这些忽略目录即可生成报告。在仓库目录安装，然后先demo、再进入自己的实验目录执行report：

```bash
python -m pip install .
agentcheck autoresearch demo
# 在包含 results.tsv 的实验目录：
agentcheck autoresearch report .
```

复现开发者控制输入，需要Git及一个非editable安装本包的Python；所有输出使用新目录：

```bash
python scripts/validate_autoresearch_pr11.py \
  --python /absolute/path/to/installed/python \
  --out artifacts/pr11-reproduction
```

驱动会生成自己的临时实验仓库，不运行其中训练脚本。需要前后对照时，先在独立环境非editable安装旧快照 `27443b1`，对旧解释器加 `--baseline`；随后对新版解释器使用 `--inputs` 指向前一次生成的 `cases/`。旧模式先核对已封存PR1的analysis/history摘要，防止误用当前源码伪装旧版。

```bash
python scripts/run_checks.py --group core --report artifacts/new-core.json
/absolute/path/to/installed/python scripts/run_checks.py \
  --group core --installed --report artifacts/new-installed-core.json
python scripts/validate_autoresearch_pr11_browser.py \
  --root artifacts/pr11-reproduction --out artifacts/new-browser
```

浏览器驱动需要另行准备Playwright/Chromium，旧UI检查需要可用Node；缺依赖须如实记录跳过或失败。浏览器脚本只打开本地HTML，阻止HTTP(S)资源请求。软件声明Python3.11+，本轮未新增3.11/3.12矩阵或远端CI执行结果。

## 当前停止点

用户评审01–05的本地修复与验收已完成。原PR1、M1及更早研究产物保留，不覆盖旧报告来伪装旧版已经正确；旧交付报告增加了勘误和可重建入口，原封存证据不改写。

当前仍没有获准的真实脱敏夜间历史、三位研究者或五位未参与设计的读者。真人一分钟判断、误选/误报、与人工TSV/Git及简单摘要的同任务比较均未运行，不能用22个浏览器记录替代。下一步先取得至少一份明确获准的历史，再开展评审所述小范围试用；是否进入PR2取决于实际绑定障碍，PR3还需要可信产物、评测协议与授权预算。当前不扩采集、训练或奖励跟随实验。
