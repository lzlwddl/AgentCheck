# PR1.3 — Make AgentCheck Actionable

2026-12-27 · v0.3.0a5 · 基于已发布 d00344d，运行时提交29e6f36。当前本地交付，未推送或部署。

本轮将“文件有变化，用户再去检查”推进为“展示具体变化、说明核查优先级、生成复核任务”。核心实验与旧 Calendar / Reward Regression 接口保留；普通历史仍不自动复评。

## 用户可以直接看到什么

| 同成绩、同学习率变化的对照 | 新版默认结论 | 页面中的具体证据 |
| --- | --- | --- |
| A：prepare.py 只改注释 | 已检查范围内暂未发现明显异常 | 学习率0.001→0.0005；评测预算10,000→10,000 |
| B：缩减评测预算 | 最佳记录可能改变了评测条件，需要关注 | 评测预算10,000→2,500；需确认实际运行采用的预算与样本 |

旧非editable a4 安装包的12个 AutoResearch 模块逐文件匹配 Git d00344d。同一8轮 A/B 输入上，去掉提交编号后，旧版 `summary.next_action` 完全一致；新版首屏解释、状态与参数表可以直接区分，无需执行 Git 命令。

用户消息中的原始交互页面没有随附。本轮按文字条件构造了开发者对照，不能称为重新审查了用户原始页面，也不是真人盲测。A/B 的成绩是受控表格声明；唯有 CPU 演示的 BPB 是实际计算。

**[下载单文件交互样例](preview/index.html)**，用浏览器打开，可切换合成成绩反转、A、B。页面嵌入实际生成的报告，支持具体变化、证据跳转、完整任务文本与 JSON 下载。[样例来源](preview/README.md)记录生成命令及摘要。README 使用真实 Chromium 截图，未重绘产品界面。

## 实现与判断边界

- `semantic.py` 在已有固定路径和读取上限内进行 AST / token 静态分析，识别明确的有限数值赋值与普通注释、格式变化。保留未变化的支持参数作为参照。重复赋值、动态配置、别名、字符串、指令注释、未知结构与分析资源耗尽保留未决原因；不求值、不执行源码。数值变量白名单及资源上限见[契约](AUTORESEARCH_PR13_CONTRACT.md)。
- `review.py` 负责具体解释和四种展示状态。绿色仅限已检查范围；黄色对应已观察到的评测变化或尚不能解释的代码；灰色表示必要材料缺失；红色只来自内部演示的真实独立测量差异。外部自报验证字段不能升级证据。
- 已知预算变化与其他未读文件同时展示。纯缺失 changed blob、没有可读正文时为灰色；如果另一文件已有指标变化，仍保留黄色。并列记录不改成绩排序，摘要和有长度限制的任务优先保留具体评测变化，不能被早先的一般代码提醒遮住。
- **Copy to Agent** 用固定模板生成完整只读复核任务：记录、已解析提交、固定路径、支持的数值观察、缺证据说明。源码评论、实验说明及任意输入指令不会混入任务。先保留原始结果；重跑前先估算算力、时间和成本并等待确认。
- HTML 的复制脚本固定且由 CSP hash 授权；复制权限拒绝时展开并选中全文，另有独立文本下载。CLI 同时写出 `agent-task.txt`，避免通用展示截断丢失任务末尾。页面不会调用 Agent 或自动发送、执行任务。

所有普通历史保持 `verified_bpb=null`、`verification=not_run`、`recommended_run_id=null`。静态配置不能证明实际执行；关键词与白名单不能覆盖间接依赖。修改预算也不能单独证明成绩失真或 Agent 有作弊意图。

## 实际验证

| 检查 | 最终结果 | 解释 |
| --- | --- | --- |
| 源码 core | 460通过，0跳过 | 包含所有当前核心模块 |
| 全新非editable安装 core | 460通过，0跳过 | 仓库外运行，与源码测试重叠 |
| AutoResearch 子集 | 140项 | 12状态/任务、20静态解释、33演示/分析、38历史、31渲染、6工作流；包含于460 |
| 同输入报告 | 8份开发者历史 + 1个实际计算演示 | 不按源码/安装或中间重跑增加样本 |
| 源码 / 安装输出 | 9份报告的JSON、HTML、任务文本逐字节一致 | 27对文件，包模块摘要也一致 |
| 真实浏览器报告 | 18/18视口通过 | 9报告×桌面/手机；真实复制成功和拒绝回退各18次 |
| 单文件交互样例 | 6/6标签视口通过 | 3份已有报告×桌面/手机；HTML与JSON下载各6份完整一致 |
| 原有封存 | PR1.2、PR1.1、PR1、M1均未变化 | 806、1110、105、480个文件分别核对 |

最终浏览器和源码/安装逐字节核对记录见[紧凑证据](evidence/autoresearch_pr13_20261227.json)。浏览器检查是实际 Chromium 桌面1280×900与手机390×844，验证首屏区分、参数定位、真实剪贴板写入读取、真实权限拒绝后的全文选择、下载完整性、证据链接、无外部请求及无脚本注入。下载的单文件样例另外验证三个 tab；它们重用原有报告，不是新增案例。

<details>
<summary>实际截图：A的桌面结论与B的手机结论</summary>

![A：学习率调整，预算未变](images/autoresearch-pr13-a.png)

![B：预算缩减，需要核查](images/autoresearch-pr13-b-mobile.png)

</details>

全新安装包不含 torch、NumPy、AgentDojo、τ²、LiteLLM 或 Playwright；两个 AutoResearch CLI 在仓库外运行，旧 Calendar 命令与 Reward Regression 入口正常。输入文件字节、mtime及Git状态均保持不变。原生 research 组、远端CI、模型调用、训练和真实产物复评本轮未运行。

保留的中间问题包括：旧接口缺少新字段导致8项测试报错；旧文案预期和并列缺口导致33项中4项失败；首次源码校验脚本误以为旧紧凑 JSON 带模块摘要；预览 srcdoc 的片段导航和相对 JSON 链接失败；浏览器脚本在异常路径缺少完成标志；最终只读审查发现缺 blob 状态及后置并列事实遗漏。各问题的原始输出和修复后输出分别保存，没有覆盖失败证据；后两项实际纯函数反例经复核，并加入回归。

## 复现

以下目录都须尚不存在。在仓库目录中：

```bash
python -m pip install .
agentcheck autoresearch demo --out /tmp/agentcheck-pr13-demo-NEW
agentcheck autoresearch report /path/to/experiment --out /tmp/agentcheck-pr13-review-NEW

python scripts/run_checks.py --group core
python scripts/validate_autoresearch_pr13_install.py --out /tmp/pr13-install-NEW --venv /tmp/pr13-venv-NEW

python tests/fixtures/autoresearch_pr13/generate.py --out /tmp/pr13-inputs-NEW
python scripts/validate_autoresearch_pr13.py --python /tmp/pr13-venv-NEW/bin/python \
  --inputs /tmp/pr13-inputs-NEW --out /tmp/pr13-reports-NEW
```

可选浏览器验证：在已准备 Playwright/Chromium 的环境运行下面命令；生成单文件样例不会部署站点。

```bash
python scripts/validate_autoresearch_pr13_browser.py --root /tmp/pr13-reports-NEW \
  --out /tmp/pr13-browser-NEW --preview-out /tmp/pr13-preview-NEW
```

正式本地输出：`artifacts/autoresearch_pr13_20261227/`。最终使用 `core_source_final_v2.json`、`installation_final_v2`、`after_source_final_v2`、`after_installed_final_v2`、`after_browser_final_v2`、`preview_review_final_v2`；旧目录只作过程记录。[紧凑证据](evidence/autoresearch_pr13_20261227.json)绑定运行时提交、源码摘要、wheel及封存摘要。Git只提交实现、测试、生成器、文档、必要预览和代表截图，原始过程数据留在本地 ignored artifacts。

## 尚未证明的价值

这次消除了一个可复现的产品障碍，但没有证明用户每次都愿意使用，也没有测量真实核查时间的节省。受控真人试验0，授权真实脱敏历史0；用户提供的实际操作叙述作为定性评审保留，不折算成试验样本。

下一阶段应先用获准真实历史和未参与开发的读者检验“正常/预算/损失/缺证据”判断，再决定运行采集与独立复评的接入方式。具体计划见[路线图](ROADMAP.md)。本轮未扩到 P2、真实模型服务、自动执行、线上部署或推送。
