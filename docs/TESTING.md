# 测试组、依赖与 CI 入口

## AutoResearch PR1.2 — current

运行时ebb28d5/v0.3.0a4：源码与独立非editable安装core各421通过、0跳过；AutoResearch101为其中子集（33分析/演示、38历史、24渲染、6工作流）。完整证据在[修复报告](AUTORESEARCH_PR12_REPORT.zh-CN.md)。旧版本计数保留在下方历史章节。

```bash
python -m unittest discover -s tests -p 'test_autoresearch*.py' -v
python scripts/run_checks.py --group core
python scripts/run_checks.py --installed --group core
```

第三条须使用非editable安装的解释器。新诊断[原样脚本与fresh-checkout步骤](../tests/fixtures/autoresearch_pr12/README.md)创建开发者输入，不调用模型。`scripts/validate_autoresearch_pr12.py --python INSTALLED_PYTHON --inputs EXISTING_INPUTS --out NEW`复用同7history+demo；源码使用显式`--source-root`。`scripts/validate_autoresearch_pr12_browser.py --root REPORTS --out NEW`为可选Playwright/Chromium检查，两视口1280×900与390×844。所有输出目录必须全新，不覆盖旧截图或结果。

最终16视口通过，基线16中8项保留验收失败；源码与安装输出逐字节相同，因此未虚报额外安装包截图。源输入内容、mtime和Gitstatus均核验不变。只在自建Git夹具禁用自动维护，保留严格只读断言。自动浏览器与脚本不能替代真实读者试用。

普通用户启动演示或调用库不需要 Benchmark、模型服务或 Playwright。以下组分开准备，测试日志会记录未选择组及跳过项。

## Historical AutoResearch PR1.1

[修复报告](AUTORESEARCH_PR11_REPORT.zh-CN.md)列出实际复现。当前core399项，AutoResearch79项包含其中；源码和全新非editable安装各399通过、0跳过。P0补丁在旧实现复现6断言失败，修复后55子集通过；剩余24新增检查与P0合计新增25项。临时100提交用受控命令预算核对行序不变性、并列优先、逐行完成状态与缓存；不固定机器相关的可检查条数。

`scripts/validate_autoresearch_pr11.py --python INSTALLED_PYTHON --out NEW`生成自建夹具和离线报告；`--inputs EXISTING_CASES`复用同输入。只有旧PR1已安装环境使用`--baseline`，该选项核对原封存源码摘要。`scripts/validate_autoresearch_pr11_browser.py --root REPORTS --out NEW`检验两视口首屏与语义；旧版用`--baseline`保留失败结果。当前新版22项通过，旧版22项是缺陷对照，不合计为44个成功案例或用户。所有浏览器依赖均为可选开发依赖，运行时包不增加它们。

## Historical AutoResearch PR1

```bash
python -m unittest discover -s tests -p 'test_autoresearch*.py' -v
python -m agentcheck autoresearch demo --out artifacts/ar-demo
python -m agentcheck autoresearch report examples/autoresearch/history --out artifacts/ar-review
```

新增54项包含在当前核心374项中。历史输入永不自动复评；实际CPU微型重算、四项对照、只读Git与无Git表格、可信边界、数值/输入/路径异常及端到端均分开验证。全新非editable安装在仓库外重跑两个命令；不需要torch、NumPy或模型/Benchmark库。源码与安装374分别通过但互相重叠，不能相加。浏览器4工程流程不当真人一分钟验收；真实脱敏历史/真实训练/上游完整链路未运行。详见[短报告](AUTORESEARCH_PR1_REPORT.zh-CN.md)。

## 奖励冲突回归

```bash
python -m unittest discover -s tests -p 'test_reward*.py' -v
python -m examples.reward_regression.reproduce --out artifacts/reward-small
```

奖励子集69项包含在当前核心320项内：真实本地副本执行与纯Mock检测边界分别记录，模型传输只用Mock。最小示例实际重跑20基线和10新策略分支；不重复加入正式600分支。[本轮报告](REWARD_REGRESSION_REPORT.zh-CN.md)给出源码/安装结果和封存输出，M2只有离线计划。真实Chromium6条记录是本地渲染检查，不是用户试验；原生研究组、远端CI和真实模型本轮未运行。

## 核心与协议单元检查

从仓库根目录执行：

```bash
python scripts/run_checks.py --group core
```

使用标准库。部分历史DOM单元检查可选Node；缺少时单列跳过，不冒充浏览器验收。测试中的模型客户端与原生协议使用明确的Mock，没有新模型采样。`--installed` 在仓库外的临时目录测试已安装包，避免从源目录回退导入：

```bash
python -m pip install .
python scripts/run_checks.py --group core --installed --report artifacts/core-installed.json
```

## 第二个独立宿主

先把包安装到新环境，再把示例单独复制到临时目录运行；不用演示类或根目录导入补丁：

```bash
python -m pip install .
cd examples/appointment_assistant
python -m unittest discover -s tests -v
python app.py
```

它有自己的预约库、确认记录、执行连接与工具参数，14个合成输入覆盖正常、偏离、缺证据与试选。10个单元测试中包含这些子用例，不能相加当作独立业务样本。

## 研究集成检查

额外准备AgentDojo本地MultiAgentDojo分发与τ² retail源码、各自兼容依赖，并将原生仓库放在AgentCheck同级。源版本与历史环境见 [研究指南](RESEARCH_GUIDE.md)、[原实验报告](REPORT.zh-CN.md)。既有本机bootstrap只复用已有环境，不是跨机器依赖锁。

```bash
LOGURU_LEVEL=ERROR LITELLM_LOCAL_MODEL_COST_MAP=True \
  python scripts/run_checks.py --group research --report artifacts/research-checks.json
```

研究组只有四个原生集成测试文件：AgentDojo、τ²、pending-order与参考策略。缺源码或依赖会失败并报告，不能当作业务失败或偷偷算通过。它不调用模型服务，也不改变原生评分器。完整任务/模型采集另需其冻结协议及本地模型服务，本轮没有执行新的采样。

## 浏览器与同输入对照

真实浏览器使用可选Playwright/Chromium；安装方式见 [官方说明](https://playwright.dev/python/docs/intro)。`scripts/validate_p1c_browser.py` 需要已安装包的新环境解释器和独立示例副本，产出1280×900与390×844真实首屏截图，并显式检查主区对象/时间位于视口内。不要用DOM模拟或图片生成替代实际截图。

```bash
python scripts/validate_p1c_browser.py --host-python PATH_TO_INSTALLED_PYTHON \
  --independent-dir PATH_TO_STANDALONE_EXAMPLE --out artifacts/new-browser-check
python studies/p1c_comparison/test_baselines.py
python studies/p1c_comparison/run_comparison.py --out artifacts/new-comparison
```

对照脚本需已安装本包。它只对13个合成最终提案报告预测与规范符合性，试选及重复点击不加样本。人工复核时间、外部接入时间和真人标注准确率未取得时保留null；不能用代理编写的预期代替人工核实。

## CI

- [.github/workflows/checks.yml](../.github/workflows/checks.yml)：核心检查与复制后的独立宿主，Python 3.11/3.12/3.13配置矩阵；不安装原生Benchmark或调用模型。
- [.github/workflows/research-checks.yml](../.github/workflows/research-checks.yml)：仅手动触发，要求预置原生源码和依赖的专用自托管runner；不能假设普通GitHub runner具备研究环境。

工作流使用官方 [checkout](https://github.com/actions/checkout) 与 [setup-python](https://github.com/actions/setup-python) 文档中的v7入口，自托管runner须与这些版本兼容。**本轮工作停留本地，远端CI尚未运行**，配置就绪不等于CI已通过。实际本机结果分别见P1c报告，未执行的Python矩阵/外部真人试用均单列。

## P1d 回归

P1d在原测试组内增加决策版本和回执语义检查，原研究组仍单列。两标签页、双击、同版本新提案和操作ID复用需要真实浏览器验证；receipt字段按原始记录追溯，不能只断言业务FAIL便算解释正确。

```bash
python scripts/run_checks.py --group core --installed --report artifacts/p1d-core.json
python studies/p1d_review/run_review.py --comparison artifacts/my-comparison --out artifacts/p1d-review
python scripts/validate_p1d_browser.py --host-python PATH_TO_INSTALLED_PYTHON --installed \
  --independent-dir PATH_TO_STANDALONE_EXAMPLE --group all --out artifacts/p1d-browser
```

真实Chromium脚本还会只读渲染独立宿主的解释变体，明确区分它与实际调用捕获检查。需先安装Playwright与Chromium，可沿用自己已有的浏览器依赖。评审文档提及的`AgentCheck_P1d_Checks.py`未在本轮提供；上述自行编写的回归不冒充其7项结果。[P1d复现](P1D_REPRODUCTION.zh-CN.md)列出实际已运行/未运行分组；配置CI不等于远端CI通过。

## 0.2.0a5 重核回归与日志归档

```bash
python scripts/run_checks.py --group core
python scripts/validate_recheck_review.py --repo . --out artifacts/new-recheck-source
python scripts/validate_recheck_review.py --repo . --installed-python PATH_TO_INSTALLED_PYTHON --out artifacts/new-recheck-installed
```

浏览器脚本需Playwright/Chromium及回环监听权限。它是按评审另写的开发回归，不是未收到的`AgentCheck_Recheck_Review.py`。`--baseline`在隔离归档中复现fd8d53b；两条正常流程、六个问题场景按桌面/手机分别记录，另两个本地日期/时区按钮场景单列，不当新增研究样本。输出目录必须新建，默认常规日志、快照、截图留在已忽略的`artifacts/`，本轮不再批量写入reviews。

核心CI和独立应用CI配置为即使失败也归档其合成测试日志/JSON报告，保留14天；管道启用pipefail，不因tee掩盖测试失败。使用官方[upload-artifact说明](https://github.com/actions/upload-artifact)的v7入口。当前工作流未触发或验证新的远端运行；配置归档不表示已经上传产物。真实浏览器截图目前由上述本地脚本生成，需要CI运行它时才会有远端截图。长期Git材料只保留代表性案例、复现脚本、紧凑验证摘要与必要研究证据，历史封存不删不改。
