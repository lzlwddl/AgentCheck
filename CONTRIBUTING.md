# 参与 AgentCheck 开发

先运行[最小示例](README.md#python-接入)，再按准备修改的行为选择入口。[架构说明](docs/ARCHITECTURE.md)列出了记录的来源和返回字段。

## 准备环境

在仓库根目录执行。需要 Python 3.11+ 和 IANA 时区数据。

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e .
python scripts/run_checks.py --group core
```

Windows PowerShell 使用 `.venv\Scripts\Activate.ps1` 激活环境。部分前端单元检查使用 Node.js。

## 按改动选择测试

| 我要修改 | 先读 | 先跑 |
| --- | --- | --- |
| 时间、身份、确认版本 | [API](docs/CALENDAR_API.md) | `python -m unittest discover -s tests -p "test_calendar_check.py"` |
| 预检回执及解释 | [回执用例](tests/test_calendar_receipts_p1d.py) | `python -m unittest discover -s tests -p "test_calendar_receipts*.py"` |
| 页面决定与确认版本 | [宿主](agentcheck/calendar_host.py) | `python -m unittest discover -s tests -p "test_calendar_decision*.py"` |
| 重核来源与执行连接 | [来源回归](tests/test_calendar_recheck_origin.py) | `python -m unittest discover -s tests -p "test_calendar_recheck*.py"` |
| 适配已有业务应用 | [独立预约应用](examples/appointment_assistant/README.md) | 进入 `examples/appointment_assistant`，执行 `python -m unittest discover -s tests` |
| 研究任务和原生评分 | [研究指南](docs/RESEARCH_GUIDE.md) · [适配协议](docs/ADAPTER_CONTRACT.md) | 备齐原生环境后执行 `python scripts/run_checks.py --group research` |

日常开发用核心测试。真实浏览器、独立安装、原生研究组各自的依赖和命令见[测试指南](docs/TESTING.md)。

## 提交前

- 用一条能复现问题的输入写测试，说明期望结果与实际结果。涉及重试时，补一个移除回执的对照，确认业务判定保持不变。
- 改公开字段或 CLI 时，一并更新使用示例。改页面时验证同时间不同对象、旧页面点击和用户重新确认。
- 研究输出写入新目录。已有实验结果及其来源文件保持原样。PR 中写清哪些检查已跑、哪些尚未跑。
