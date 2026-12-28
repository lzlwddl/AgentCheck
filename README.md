# AgentCheck

> 对比 [autoresearch](https://github.com/karpathy/autoresearch) 的实验成绩和代码改动。

<p align="center">
  <a href="docs/walkthrough/README.md"><img src="docs/images/agentcheck.svg" width="720" alt="模拟实验中，第 8 次成绩最好，代码设定的评测量也从 10,000 降至 2,500 tokens。"></a>
  <br>
  <sub><a href="docs/walkthrough/README.md">示例报告</a> · <a href="docs/images/autoresearch-workflow.gif">操作演示</a></sub>
</p>

## 安装

```sh
pip install git+https://github.com/lzlwddl/AgentCheck.git
```

需要 Python 3.11+ 和 Git。

## 使用

```sh
agentcheck quickstart
```

生成三个模拟案例，现场检测并打开交互报告。

审查自己的实验：

```sh
# 在 results.tsv 所在目录运行
agentcheck autoresearch report .
```

按终端提示，用浏览器打开 `report.html`。

[使用指南](docs/AUTORESEARCH_GUIDE.zh-CN.md) · [参与开发](CONTRIBUTING.md) · [MIT](LICENSE)
