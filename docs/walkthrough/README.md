# 一次实验审查：从参数变化到复核任务

[下载报告](report.html)后在浏览器打开，即可查看参数、定位记录及复制任务。GitHub文件页请选择 **Download raw file**。也可读取[报告JSON](report.json)或[完整任务文本](agent-task.txt)。页面可离线使用，未部署在线站点。

![AgentCheck 实际报告](../images/autoresearch-workflow.png)

[查看29秒操作GIF](../images/autoresearch-workflow.gif)。过程依次展示：

1. 在包含 `results.tsv` 与 Git 历史的项目根目录执行 `agentcheck autoresearch report .`。
2. 打开命令实际生成的报告，看到第8条记录相较此前最佳第7条的变化。
3. 点击“查看具体变化”，看到评测预算 **10,000 → 2,500 tokens**。
4. 展开“参数位置与解释”，定位到 `prepare.py` 的对应行。
5. 点击 **Copy to Agent** 并展开完整任务，交给自己选择的 Agent 复核。

## 这份素材来自哪里？

使用[受控历史生成器](../../tests/fixtures/autoresearch_pr14/generate.py)的 `ab_budget` 项目，含8条人工构造的成绩声明。它不是8次真实模型训练，也不是用户访谈。首页的100次实验与15%提升另为场景示意，不是此样例的测量结果。

命令由独立安装的 v0.3.0a7 实际执行；报告是普通历史审查输出，独立复评值和推荐训练起点仍为空。GIF的第一屏将真实CLI输出原样回放，明确标记为**输出回放，非终端录像**；后续画面来自真实Chromium的打开、点击、滚动与复制操作，没有重绘界面或改写参数。

最终GIF为29.25秒、1000×703、约3.8MB；从原始浏览器视频以4fps抽帧、缩放并进行GIF调色板编码，静态截图直接复制自浏览器。录制保留了原始视频、117帧、动作时序和命令输出。最初录制也保留：后一次额外展开了参数说明并减小文件体积，不是修正实验结果。

实际复制的636字符与DOM文本、报告JSON及任务文件一致。手机390×844上，绿色、黄色和灰色三种状态均检查了首屏标签、页面溢出、复制、全文下载及真实权限拒绝后的回退。桌面录制为1280×900。这些是工程检查，不能代替真人可用性研究。

[来源摘要](provenance.json)列出运行时提交、文件摘要及媒体来源；[整轮验证](../evidence/readme_workflow_20261228.json)记录安装与测试。所有素材均无音乐，不需要模型、密钥或GPU。

## 自己重建报告

在AgentCheck仓库目录安装后，生成全新的构造历史，再运行审查：

```bash
python -m pip install .
python tests/fixtures/autoresearch_pr14/generate.py --out /tmp/agentcheck-inputs-NEW
agentcheck autoresearch report /tmp/agentcheck-inputs-NEW/ab_budget
```

所有输出目录都应尚不存在。使用自己的项目时，直接向 `report` 传入实际目录，不需要生成器。

## 重录操作过程

录制脚本是可选开发工具，需另备Playwright/Chromium及ffmpeg/ffprobe环境；不进入AgentCheck的运行时依赖。先用已安装的AgentCheck生成一份缺Git的控制报告，再用浏览器环境执行录制脚本：

```bash
agentcheck autoresearch report examples/autoresearch/history --out /tmp/agentcheck-gray-NEW
python scripts/capture_autoresearch_walkthrough.py \
  --python /absolute/installed-agentcheck-env/bin/python \
  --gray-report /tmp/agentcheck-gray-NEW/report.html \
  --out /tmp/agentcheck-capture-NEW --fps 4
```

`--python`指定非editable安装的解释器，其同目录必须有 `agentcheck` 入口。录制脚本自行创建构造项目与临时数据目录，验证原输入和包源码未改变，并保存输出副本。可用 `--expected-commit` 绑定指定的完整提交；本素材绑定 `73fea4f551001a9ee80d3b861032bada3b252a6d`。
