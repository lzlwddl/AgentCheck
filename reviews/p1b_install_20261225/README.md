# P1b 最终干净安装验证

通过：版本0.2.0a2，离线构建非editable wheel，在新建无pip虚拟环境安装。仓库外使用-I隔离模式与console入口运行，无PYTHONPATH补丁；agentdojo、tau2、litellm、pydantic、playwright均未安装。包内真实回放data/calendar_replay_a.json与HTML资源均存在。

CLI流程A为OK、B为REVIEW、C为REVIEW（等待用户更新确认），默认旧CLI仍为REVIEW。四个测试文件均用已安装包从/tmp执行：test_calendar_experiment.py.log: 12项, test_calendar_input_validation.py.log: 13项, test_calendar_host_p1b.py.log: 8项, test_calendar_tools.py.log: 4项。详细命令、完整输出、wheel和源码SHA256见installation.json及各测试日志。

自动安装检查耗时2.605286秒；这不是外部用户五分钟上手试用，没有模型请求或网络请求。临时构建/venv已清理，实际命令可替换临时路径复现。
