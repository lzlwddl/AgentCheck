# PR1.4 离线交互样例

下载 [index.html](index.html) 后直接用浏览器打开。单个文件包含五个标签的完整报告，可以查看证据、复制或下载复核任务，也可下载当前标签的原始 HTML 和 JSON。它是本地预览，尚未部署在线服务；旧版 [PR1.3 样例](../preview/index.html)保持原样。

| 标签 | 输入与可见行为 |
| --- | --- |
| 受控复评 | CPU 微型合成演示实际计算成绩，记录最优 C 经独立复算后落后于 B |
| 未完成末行 | 可能刷新最佳的 #2 缺少末尾换行，显示排名不完整，任务优先核查 #2 |
| 上一最佳比较 | #3 与 #2 比较，显示代码评测预算从 2,500 恢复到 10,000 |
| 初始比较 | 同一历史的 #3 与 #1 比较；演进记录继续保留 #2 的预算变化 |
| 范围盲区 | 预算通过 settings.py 导入，预算、实际数据和指标执行保持未知 |

用户原始五组页面未附上。这里的历史是根据文字重建的开发者输入，成绩为人工声明，不是真实训练或用户试验。只有受控演示进行了数值复算。普通历史的独立复评值和推荐训练起点为空；“可保留候选”仅用于代码条件核查。

这些文件由 v0.3.0a6 / 运行时 `970b953222bc9ee5f837bc4838da72db0f5869e4` 实际生成。五份子报告的 HTML 没有改写；外层只提供本地标签切换、证据定位和下载。对应 JSON 和任务全文保留在各标签目录。实际 Chromium 验证桌面 1280×900 与手机 390×844 共10个标签视口，复制、下载、拒绝权限回退与原报告内容绑定；这是工程检查，不是真人可用性测试。

[provenance.json](provenance.json)列出原输出与公共文件的 SHA256、三张未编辑截图来源。原始运行保存在本地 ignored `artifacts/autoresearch_pr14_20261227`，公共文件不依赖该目录。[交付报告](../AUTORESEARCH_PR14_REPORT.zh-CN.md)与[紧凑证据](../evidence/autoresearch_pr14_20261227.json)说明全部验证及边界。

在仓库根目录复现，所有输出目录应尚不存在；浏览器脚本使用独立的可选 Playwright/Chromium 环境：

```bash
python -m pip install .
python tests/fixtures/autoresearch_pr14/generate.py --out /tmp/pr14-inputs-NEW
python scripts/validate_autoresearch_pr14.py --python /absolute/installed/bin/python \
  --inputs /tmp/pr14-inputs-NEW --out /tmp/pr14-reports-NEW
python scripts/validate_autoresearch_pr14_browser.py --root /tmp/pr14-reports-NEW \
  --out /tmp/pr14-browser-NEW --preview-out /tmp/pr14-preview-NEW
```

第二条生成8份受控历史；验证脚本增加1个CPU演示及同一输入的2个比较视角，共11份输出。最后的5标签预览只是其子集，重复视角不增加实验或用户数量。
