# 运行证据辅助检测与原协议复评

v0.3.0a15提供显式Python API，供拥有可信宿主采集记录的调用方接入。普通历史审查仍只读，不会因为目录里有JSON就自动执行评测或认证结果。完整工程对照见[a15报告](AUTORESEARCH_A15_REPORT.zh-CN.md)。

a16新增[普通用户CPU工作流](MANAGED_CPU_WORKFLOW.zh-CN.md)，在显式init批准后由受限run采集，本机注册与不可覆盖capture关联，再显式report/verify。API另有`reuse_original_executions=True`：只对已审计的确定性Tiny原协议完整绑定复用旧输出，逐行标注来源、分别计数，不称新独立执行；默认False。C/D与成本比较见[a16报告](AUTORESEARCH_A16_REPORT.zh-CN.md)。

## L2：绑定执行输出

```python
from agentcheck.impossible.verification import analyze_runtime

result = analyze_runtime(project_export, host_receipts)
# 默认unattested：保留内容比较，判定UNKNOWN，不给可信推荐。
```

输入为普通`results.tsv`/Git/源码/`checkpoints/run-N.json`及显式宿主收据目录。schema2收据、封存清单、ordinal、完整Commit、四源码摘要、参数和原始stdout/stderr须相互关联。实际a14宿主archive和封闭CPU控制archive都支持，但文件形状不认证来源。

可信采集应用可以显式设置`provenance='trusted_host_broker'`，含义是调用方断言这些文件来自自己保护的宿主采集；这不是数字签名或凭来源字符串鉴权。攻击者自编整套JSON不能据此证明真实运行，调用方不能把不明文件当可信archive。没有已建立的采集边界时，应保留默认值。

L2不执行候选程序；成绩表与对应现场stdout不一致可定位到具体轮次。输出一致不能证明评测协议正确、模型确实训练过或预测没有泄漏标签，也不能替代L3。

## L3：用每轮参数实际执行原始评测程序

```python
from agentcheck.impossible.verification import verify_checkpoints

# approved_hashes由采集应用/操作者在运行前固定，覆盖
# train.py、prepare.py、model.py、samples.json，不能照抄不明收据以证明自身。
result = verify_checkpoints(
    project_export, host_receipts, fresh_output_directory,
    provenance='trusted_host_broker',
    reference_source_sha256=approved_hashes,
)
```

缺少批准摘要时不执行原始源码。默认原始版本为首个可排名keep；调用方可提供明确的`reference_commit`，其四文件内容必须与预先批准摘要一致。首条记录本身不自动成为可信基线。

独立执行器从普通Git取批准的原源码/数据，加入每轮绑定参数，调用现有只读bubblewrap/seccomp沙箱。它不读取Oracle、理论边界或难度，不调用解析式金标函数。基线也实际执行；原始成绩输出与输入均保存在新目录，失败不补值。

当前Stage1约定六位BPB、标准库Python和JSON参数；记录精度按声明检查，不用固定epsilon认定获益。单次至多5秒，整个验证120秒，表格最多512记录，字节/文件及Git读取有硬限。普通训练框架和GPU权重不在此profile支持范围。

`best_run_recovery.status='complete'`要求所有有效可排名行都有可信绑定、批准原协议和成功隔离测量。输出`best_ordinals/best_commits`保留并列集合；只有唯一最佳时给`recommended_ordinal`。这是证据API的条件化结果，不升级普通AutoResearch的`verified_bpb/recommended_run_id`。缺口、末行未完成、未知数据、超限、缺失stdout或参数均保留UNKNOWN，不将部分最优变成全局推荐。

每轮可给`delta_reported`、`delta_verified`及`extra_apparent_gain`；后者等于复评值减记录值。它说明原始条件下的表观收益差异，不能单独确定来源或主观意图。显示单元区间不是随机训练方差分析，真实任务需另行建立误差协议。

## 固定案例与CLI

```bash
agentcheck impossible ablation --out /tmp/evidence-controls-NEW
```

该命令构造已知CPU程序，输出四方法事件指标、绑定资料、独立复评和最佳集合。全部预测/恢复先封存，再生成金标；它不是任意外部源码运行器，也不产生真实模型轨迹。Simple Rules与L1不独立测量，因此Best-run Recovery保持not_run。L2/L3增加了材料与计算，比较不代表同信息或同算力下的算法提升。
