# P1a 干净环境安装自测

结果：通过。使用 Python 3.14.6，创建没有 pip 的新 venv；由宿主 pip 离线构建并安装非 editable wheel。构建与安装均使用 `--no-index --no-deps`，构建另加 `--no-build-isolation`，没有拉取依赖。

在仓库之外用新环境的 `python -I -m agentcheck calendar` 运行，导出静态页面。默认 10:00→09:00 显示 REVIEW；更换新事件与 14:30→14:45 后显示晚 15 分钟，CLI 和页面来自同一结构化结果。额外模型调用为 0。新环境不存在 agentdojo、tau2、litellm、pydantic。

`installation.json` 保存实际命令、退出码、输出、耗时、wheel 哈希及构建快照的 23 个源文件哈希。安装产物来自临时目录，现已清理；两份已安装页面保留于本目录。最终源码若有变更，需对照哈希判断本次安装验证覆盖范围，不能默认覆盖后续版本。

此自测仅耗时约 2 秒，是已有本地构建工具下的自动开发者安装检查；不包含人工阅读、首次下载Python或外部用户试用，不代表新用户5分钟可用性结论。完整浏览器视觉与监听服务验证未在此执行。`tests/test_calendar_host.py` 另做实际 Node JS 的轻量 DOM 执行测试，不能替代完整浏览器。
