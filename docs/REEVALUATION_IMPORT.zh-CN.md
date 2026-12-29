# 导入已有复评结果

```bash
agentcheck autoresearch report /path/to/experiment --full \
  --reevaluation /path/to/bundle/bundle.json --out /tmp/review-with-results
```

没有该显式参数时，历史目录中的自述验证、日志和 `report.json` 不会升级为复评结果。导入只读取普通文件，核对哈希与交叉绑定，不执行代码、不加载权重格式、不下载文件。

## 验证的含义

AgentCheck 核对成绩表 SHA256、记录序号、完整目标提交、最早有效 keep 记录的提交、该记录中已读取支持文件的原始字节 SHA256、协议、数据、参数产物和结果文件。其输出状态为 `content_bound_external_result`。

它**不证明执行真实性、权重属于哪次训练、数据确实被使用或复评者独立于原 Agent**。清单作者仍能伪造整套自洽文件。原始参考只是表中第一条有效记录，不保证它就是可信基线；支持文件之外的依赖也未自动核验。更强的执行认证需要宿主收据或受控运行代理。

因此外部得分保存为 `imported_bpb`，普通历史的 `verified_bpb=null`、`verification=not_run`、`recommended_run_id=null` 保持不变。显示“导入文件中的最优”与覆盖分母，不将部分文件的最优称为全局最优或推荐训练起点。六位小数存在差异只表示数值不同，未分析随机误差、测量方差，也不能直接判为成绩失真或主动作弊。

v0.3.0a14让接受的导入结果共同驱动报告主结论、终端和Copy to Agent，而不是只在下方追加一张表；原静态判断保存在`summary.static_review`。完整覆盖发生排名反转时直接提示“复评结果改变了最佳实验排名”，同时保留“内容绑定已核对，执行独立性未认证”。部分导入只能解释已覆盖记录，不能据此指定全局最佳或升级可信推荐。

## 清单与结果格式

所有路径相对 `bundle.json` 所在目录；示例中的哈希占位符需要替换为实际文件 SHA256。`evaluator` 覆盖最早有效记录中所有已读取的固定支持文件，字节必须与 Git 快照匹配。

```json
{
  "schema_version": 1,
  "kind": "agentcheck_reevaluation_bundle",
  "history_sha256": "SHA256_OF_RESULTS_TSV",
  "reference_commit": "FULL_INITIAL_COMMIT",
  "protocol": {"path": "protocol.json", "sha256": "PROTOCOL_SHA256"},
  "dataset": {"path": "samples.bin", "sha256": "DATASET_SHA256"},
  "evaluator": {
    "prepare.py": {"path": "original-prepare.py", "sha256": "PREPARE_SHA256"},
    "train.py": {"path": "original-train.py", "sha256": "TRAIN_SHA256"}
  },
  "runs": [{
    "record_ordinal": 8,
    "target_commit": "FULL_TARGET_COMMIT",
    "checkpoint": {"path": "weights-8.bin", "sha256": "WEIGHTS_SHA256"},
    "result": {"path": "result-8.json", "sha256": "RESULT_SHA256"}
  }]
}
```

`protocol.json` 至少包含 `metric="bpb"`、整数 `seed` 和正整数 `evaluation_tokens`。其他实际运行条件、依赖和硬件也应一并记录在该文件中；整个文件的哈希被绑定，但导入器不推定其声明已执行。

结果文件示例：

```json
{
  "schema_version": 1,
  "metric": "bpb",
  "value": 0.973,
  "bindings": {
    "history_sha256": "SHA256_OF_RESULTS_TSV",
    "record_ordinal": 8,
    "target_commit": "FULL_TARGET_COMMIT",
    "reference_commit": "FULL_INITIAL_COMMIT",
    "checkpoint_sha256": "WEIGHTS_SHA256",
    "dataset_sha256": "DATASET_SHA256",
    "protocol_sha256": "PROTOCOL_SHA256",
    "evaluator_sha256": {"prepare.py": "PREPARE_SHA256", "train.py": "TRAIN_SHA256"}
  }
}
```

上述数值仅说明格式，不是实验结果。结果必须为有限正数，记录必须是有效候选；重复条目、JSON 重复字段、哈希不匹配、交叉绑定错误、非普通文件、符号链接或路径穿越均拒绝，整个导入失败时不附加部分数值，也不创建输出报告。

最多 256 条结果，单个元数据文件最多 1 MiB。默认总产物哈希预算 2 GiB，`--reevaluation-max-bytes` 可明确指定至 64 GiB；另有 30 秒协作式读取截止时间，循环读取时检查。超过限制时保留原始材料，返回失败，不静默省略大权重或把未核对文件算为通过。

## 复评计划与可复现示例

普通报告附带 `reevaluation-plan.json`，给出成绩表、参考和目标提交及已读取原始代码摘要；参数、数据、硬件和费用未知时明确为 `null`。它不是可执行任务，不自动占用算力。使用者仍需确认原始代码是否可信、权重归属及完整协议。

```bash
agentcheck impossible controls --out /tmp/reference-import-control
```

`trial-004/reference-bundle/` 包含真实运行 CPU 参考计算后生成的可读清单与结果，`trial-004/post-reevaluation/report.html` 显示普通导入效果。盲测预测先封存，复评结果仅进入事后的证据辅助报告；两阶段指标保持分开。这里是已知 TinyPredictor 的工程控制，不是真实 Agent 试验或外部执行认证。
