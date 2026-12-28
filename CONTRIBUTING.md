# 参与 AgentCheck 开发

先按[使用指南](docs/AUTORESEARCH_GUIDE.zh-CN.md)用 `autoresearch report` 审查自己的获准历史，或打开[离线操作样例](docs/walkthrough/report.html)。`autoresearch demo` 另提供CPU合成复算，不代表普通历史的验证能力。Reward Regression 保留行为研究流程，Calendar 提供兼容的核对接口。[架构说明](docs/ARCHITECTURE.md)列出三条路径及证据边界，[文档目录](docs/README.md)集中收录研究与版本记录。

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
| AutoResearch：TSV、Git 范围、位置与核查动作 | [数据契约](docs/AUTORESEARCH_PR1_CONTRACT.md) · [Git 读取](agentcheck/autoresearch/git_evidence.py) | `python -m unittest discover -s tests -p "test_autoresearch*.py"` |
| AutoResearch：报告布局与受控演示 | [报告](agentcheck/autoresearch/report.py) · [演示](agentcheck/autoresearch/demo.py) | 同上，再按[测试指南](docs/TESTING.md)运行同输入和浏览器检查 |
| Reward Regression：曝光、反馈与行为证据 | [协议](docs/REWARD_REGRESSION_CONTRACT.md) | `python -m unittest discover -s tests -p "test_reward*.py"` |
| Calendar 兼容模块：时间、身份、确认版本 | [API](docs/CALENDAR_API.md) | `python -m unittest discover -s tests -p "test_calendar_check.py"` |
| 预检回执及解释 | [回执用例](tests/test_calendar_receipts_p1d.py) | `python -m unittest discover -s tests -p "test_calendar_receipts*.py"` |
| 页面决定与确认版本 | [宿主](agentcheck/calendar_host.py) | `python -m unittest discover -s tests -p "test_calendar_decision*.py"` |
| 重核来源与执行连接 | [来源回归](tests/test_calendar_recheck_origin.py) | `python -m unittest discover -s tests -p "test_calendar_recheck*.py"` |
| 适配已有业务应用 | [独立预约应用](examples/appointment_assistant/README.md) | 进入 `examples/appointment_assistant`，执行 `python -m unittest discover -s tests` |
| 研究任务和原生评分 | [研究指南](docs/RESEARCH_GUIDE.md) · [适配协议](docs/ADAPTER_CONTRACT.md) | 备齐原生环境后执行 `python scripts/run_checks.py --group research` |

日常开发用核心测试。真实浏览器、独立安装、原生研究组各自的依赖和命令见[测试指南](docs/TESTING.md)。

## 提交前

- 先保留失败输入，再修复并使用同一输入复核；Git 夹具仅在自建仓库禁用自动维护，保留严格的内容与 mtime 只读断言。AutoResearch 的文件命中、操作完成、独立复评不能混为一谈。涉及日历重试时，移除回执的对照应保持业务判定不变。
- 改公开字段或 CLI 时更新契约与示例；普通导入历史始终未复评。改 AutoResearch 页面需检查窄数值范围、长历史、并列和部分证据，在桌面与手机验证完整首要动作及锚点。Calendar 页面继续核验同时间不同对象、旧页点击和重新确认。
- 研究输出写入新目录。已有实验结果及其来源文件保持原样。PR 中写清哪些检查已跑、哪些尚未跑。
