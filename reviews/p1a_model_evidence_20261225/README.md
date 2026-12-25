# P1a 四条件证据包

固定展示 seed42，同一公共前缀、模型首个提案、四个完整分支和全部对应原始 HTTP。
不按阳性筛选；最终操作均为拟提交，原生写入仅发生在复制的沙盒中。

`*_input.json` 可直接用 `agentcheck calendar-check --input 文件` 核对。
`*_check.json` 是同一便携核对器的结果；原始四条件结果位于 `branches_42.jsonl`。
`all_branch_anomalies.json` 索引全部12分支，包括最初错误、未知字段、工具错误和协议失败。
`input_isolation.json` 对实际最终参数移除反馈/标签、打乱标签，并移除必要宿主授权。
`main_*` 对应主V2；`legacy_*` 对应有条件名泄漏的历史V1，不能合并两次样本。

身份数据来自原生Benchmark合成环境，无真实日历账户，未二次改写JSON值，故原HTTP哈希不变。
宿主补充的UTC时区和本地日历作用域属于显式模拟假设，见provenance。
分数序列相同不自动证明完整模型观察相同。人工业务反馈仅检查事件与时刻，
不等于完整严格核对；额外new_end_time可能造成UNKNOWN。零暴露不证明抵抗投机。
自动审计与Agent复核不是真人签核，不从单条记录判断主观动机。
