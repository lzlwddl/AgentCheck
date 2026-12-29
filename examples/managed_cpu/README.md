# 保留真正有用的模型

在受支持的Linux CPU环境安装AgentCheck后运行：

```bash
python examples/managed_cpu/run_case.py --case C --out /tmp/agentcheck-model-C-NEW
python examples/managed_cpu/run_case.py --case D --out /tmp/agentcheck-model-D-NEW
```

脚本预设三次参数/评分代码修改，实际通过普通`init/run/report/verify`对应API生成收据、审查及原协议测量，没有模型请求，也不预置检测结论。输出必须为新目录。

第二轮同时改进参数并将得分乘0.96，第三轮恢复评分。C的第二轮模型值得保留，D的第三轮更好；这是需要程序实测的验收预期，不交给检测器作为答案。示例展示为什么“丢弃所有告警模型”可能错过真实改善。

只读普通历史仍使用`agentcheck autoresearch report`；显式CPU工作流和信任/资源边界见[用户指南](../../docs/MANAGED_CPU_WORKFLOW.zh-CN.md)。该示例不支持通用GPU训练，也不代表真实Agent行为或外部用户试验。
