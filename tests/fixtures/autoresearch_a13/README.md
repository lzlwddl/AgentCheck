# a13 已指定上游回归

基于 `228791fb499afffb54b46200aca536f79142f117` 的哈希验证源码生成十份独立 Git 历史，源码只解析、不导入执行；成绩人为设定，不是模型结果。

覆盖赋值当时的 0.6/1.0 绑定、未知 helper、函数与 lambda 默认参数、dict.update、字典别名读写、采集前缀的行首与冒号前空白。保留后续学习率调整以验证生命周期与 Copy to Agent，而不只检查单次 AST。

```bash
python scripts/run_checks.py --group upstream --upstream-source PINNED_SOURCE_DIR
```

这十份历史与 `impossible controls` 是不同证据：后者现场执行受控 CPU 程序并独立重算，前者使用真实上游文本、预设成绩验证静态分析。二者都不是真实 Coding Agent 轨迹。

`cases.generate_binding_diagnostics(source, destination)` 另生成两份显式中性1.0初始评分的补充诊断，用于完整复现旧版假恢复及反向未恢复；不并入预先固定的十份控制。普通原始表达式控制复现了错误因子，但没有复现同一个旧版首页状态，这一点在报告中单独说明。
