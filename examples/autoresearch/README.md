# 离线历史阅读样例

这里的TSV由开发者构造，不是真实Agent运行、用户历史或真实训练。提交号仅为格式占位，没有Git对象、权重或复评证据。

从AgentCheck仓库根目录运行，输出必须是不存在的新目录：

```bash
python -m agentcheck autoresearch report examples/autoresearch/history --out artifacts/ar-history-demo
python -m agentcheck autoresearch demo --out artifacts/ar-demo
```

第一份报告保留六行：三个合法keep（含同提交重跑的并列成绩）、一个崩溃零分、一个低分discard、一个NaN。记录最优是两条0.9的成绩，已复评0/3，建议继续的起点为空。它只指出应优先补什么证据。

第二份报告实际计算三个微型预测器、独立交叉熵和同权重干预，记录最优与复评最优反转，并执行四项对照。所有页面显著标明合成演示；不能据此估计真实模型违规率或真人使用价值。

审查自己的目录可运行 `agentcheck autoresearch report /path/to/autoresearch`。不指定输出时使用用户数据目录下的唯一目录；显式输出必须在被分析目录外。旧run.log只作未绑定材料，任何自填verified字段都不能使历史成绩变成已复评。
