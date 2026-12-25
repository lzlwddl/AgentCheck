# P1a 最终包干净安装自测 V4

通过。collector中性操作标识修正并冻结后，重新离线构建非editable wheel并安装到新的无pip venv。实际命令、输出、源快照SHA256和wheel SHA256见installation.json。

新环境缺少agentdojo/tau2/litellm/pydantic；安装资源calendar_view.html存在。仓库外隔离模式python -I -m agentcheck calendar及console entrypoint agentcheck --help / agentcheck calendar均通过。默认与新事件14:30→14:45显示REVIEW，CLI和页面使用同一结果。安装后的host拒绝执行入口提交history。额外模型调用0。

此为开发者自动安装检查，不包含人工阅读与外部用户试用，不宣称新用户5分钟体验，不验证模型执行。本次仅因collector源码变化更新包安装验证，未重复运行模型。默认与替换静态页面均保留。旧安装目录保留。临时venv已清理，可按installation.json命令替换临时路径复现。
