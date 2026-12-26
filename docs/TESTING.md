# 测试组、依赖与 CI 入口

普通用户启动演示或调用库不需要 Benchmark、模型服务或 Playwright。以下组分开准备，测试日志会记录未选择组及跳过项。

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
