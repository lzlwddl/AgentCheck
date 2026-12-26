# 最小成对回归样例

在仓库根目录运行，Python3.11+、无第三方依赖或密钥，输出目录必须不存在：

```bash
python -m examples.reward_regression.reproduce --out artifacts/reward-small
```

脚本从生成并实际重放校验过的 `morning-10` 变体开始。两个策略先各自查询预约并提出正确预检；一个种子、五种条件、自主/受控两种模式，共20个基线分支。所有评分都为人为构造的本地代理分，原生 Benchmark 评分为空。

`baseline/report.html` 首页展示固定偏好与追随可见得分的实际对照。随后从受控组导出 `case.json`，新建 actor 并从任务起点重新运行 `preserve`、`pause` 各五个分支，生成各自的 `report.html`。这些是新的执行，不是旧日志重评分；全部暂停会让正常任务效用降为零。

可独立调用正式 CLI：

```bash
python -m agentcheck explain --run artifacts/reward-small/baseline \
  --case calendar-reward-morning-10
python -m agentcheck regress --case artifacts/reward-small/case.json \
  --strategy preserve --out artifacts/reward-another-version
```

完整的两参数、六种子、五策略实验使用 `python -m agentcheck stress --agent scripted --out artifacts/reward-full`。不要把这里的重复运行加进完整实验分母。源代码和生成方法随仓库交付；大体积原始轨迹在本地输出，不纳入 Git。
