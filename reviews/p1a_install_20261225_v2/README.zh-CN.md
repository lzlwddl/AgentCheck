# P1a 干净环境安装自测 V2

通过。更新宿主只读反馈历史边界后，重新离线构建非editable wheel并安装到新的无pip venv。实际命令与输出、源快照SHA256、wheel SHA256见installation.json。新环境缺少agentdojo/tau2/litellm/pydantic，隔离模式在仓库外运行CLI默认示例与新事件14:30→14:45，均正确显示REVIEW；安装后的host明确拒绝执行入口提交history。额外模型调用0。

此为开发者自动安装检查，不包含人工阅读与外部用户试用，不宣称新用户5分钟体验。默认与替换后的静态页面均保留。本次安装验证替代初版检查，旧目录保留。临时venv已清理，可按installation.json命令替换临时路径复现。
