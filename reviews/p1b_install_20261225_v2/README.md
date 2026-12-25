# P1b 最终界面版干净安装验证

最终包版本0.2.0a2的离线非editable wheel、新建无pip venv、仓库外-I与console入口均通过。agentdojo、tau2、litellm、pydantic、playwright均不存在；内置回放JSON和HTML资源完整。

A=OK，B=REVIEW，C=REVIEW等待用户改口，默认CLI保留。四个测试文件以已安装包、无PYTHONPATH补丁从/tmp执行：experiment12、input_validation13、host_p1b8、tools4，共37项通过。完整命令和测试日志、wheel及最终源码SHA256均保留。

此目录绑定最终UI文案；首版安装记录保留，不合并为新用户样本。自动安装自测耗时2.647007秒，不是外部用户五分钟体验；无模型或网络请求。
