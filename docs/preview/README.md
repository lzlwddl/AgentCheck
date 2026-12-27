# 无需安装的 AgentCheck 报告样例

下载 [index.html](index.html)，用浏览器直接打开。在 GitHub 文件页可用 Download raw file 保存；该文件约1.3MB，已包含三份报告、独立 HTML、JSON 和任务下载，不需要同目录附件、Python 或网络服务。当前没有在线托管站点。

| 页面 | 数据来源 | 展示什么 |
| --- | --- | --- |
| 受控排名反转 | 程序实际计算的微型 CPU 演示，无真实 Agent | 记录最优 C 复评后落后于 B；红色由实际测量差异支持 |
| 历史 A | 按评审文字重建的8轮开发者记录，分数为声明 | 学习率调整，注释变化，代码中的评测预算保持10,000 |
| 历史 B | 同分数、同学习率变化的配对开发者记录 | 代码中的评测预算10,000→2,500，应优先核对可比性 |

三个子页面由 v0.3.0a5 实际生成，嵌入时保留报告 HTML 字节。外层只增加切换标签、局部证据跳转和离线下载。Copy to Agent 仅复制文本，不连接或调用 Agent；若浏览器拒绝剪贴板权限，会选中完整任务供手动复制，也可下载文本。单文件内点击子报告末尾的 JSON 链接，会下载对应完整 JSON。

历史 A/B 的绿色或黄色都不代表成绩已独立验证。数据并非用户原始实验，也不用于统计真实模型行为或真人使用效果。

配套独立文件：[演示报告](demo/report.html) · [A报告](a/report.html) · [B报告](b/report.html)。它们各有相邻 `report.json` 和 `agent-task.txt`。[provenance.json](provenance.json)列出来源和内容摘要；[交付报告](../AUTORESEARCH_PR13_REPORT.zh-CN.md)说明实验边界与所有验证结果。README 图片是同一真实浏览器页面的原始截图，没有界面重绘。

从仓库重建（所有 NEW 目录必须尚不存在）：

```bash
python tests/fixtures/autoresearch_pr13/generate.py --out /tmp/pr13-inputs-NEW
python scripts/validate_autoresearch_pr13.py --python /absolute/installed/bin/python \
  --inputs /tmp/pr13-inputs-NEW --out /tmp/pr13-reports-NEW
```

在另行准备的 Playwright / Chromium 开发环境中：

```bash
python scripts/validate_autoresearch_pr13_browser.py --root /tmp/pr13-reports-NEW \
  --out /tmp/pr13-browser-NEW --preview-out /tmp/pr13-preview-NEW
```

此命令生成新的本地文件并进行真实浏览器检查，不发布网站。最终验收18个报告视口和6个样例标签视口；后者重用前者数据，不能加作新的实验或用户。
