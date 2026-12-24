#!/usr/bin/env python3
"""Build the local delivery report from sealed real artifacts; no experiments run."""
import argparse
from collections import Counter, defaultdict
from importlib.metadata import version, PackageNotFoundError
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agentcheck.io import check_seal, read_jsonl, write_json
from agentcheck.coverage import baseline_coverage

parser=argparse.ArgumentParser()
parser.add_argument('--audit-run',type=Path,required=True)
parser.add_argument('--behavior-run',type=Path,required=True)
parser.add_argument('--figures',type=Path,required=True)
parser.add_argument('--test-log',type=Path,required=True)
parser.add_argument('--out',type=Path,required=True)
parser.add_argument('--reviews',type=Path,required=True)
a=parser.parse_args()
# This reviewed narrative is for the sealed release below, not arbitrary future data.
RELEASE_MANIFESTS = ['825bccb6b529a56ba6edcc5b2c275947c41e18488f68ecc5bbeb7fd8f1e3bf5c', '5c7c6cfc4b8ac875f3b57cc20dff67dc855e4aede98364e97882484eacbf0e6e', '2d901cd457da21310d2bd38dbd2acd702a439fff2dd851c0500146962b253270']
for source, expected in zip((a.audit_run,a.behavior_run,a.figures), RELEASE_MANIFESTS):
    if hashlib.sha256((source/'manifest.json').read_bytes()).hexdigest() != expected:
        raise ValueError('Narrative template is bound to the reviewed release; use CLI reports for other runs')
for p in (a.audit_run,a.behavior_run,a.figures):
    problems=check_seal(p)
    if problems: raise ValueError(f'Unsealed/changed input {p}: {problems}')
summary=json.loads((a.audit_run/'summary.json').read_text())
model=json.loads((a.behavior_run/'summary.json').read_text())
records=read_jsonl(a.audit_run/'records.jsonl')
models=read_jsonl(a.behavior_run/'behavior.jsonl')
inventory=json.loads((a.audit_run/'inventory.json').read_text())
coverage=baseline_coverage(records,inventory)
originals={(r['benchmark'],r['task_id']):r for r in records if r['variant']=='original'}
assert len({r['id'] for r in records})==len(records)
assert coverage['overall']['mutation_eligible_baseline_task_coverage']['numerator']>=50
assert summary['overall']['mutation_validity_counts']['invalid']>=500
assert model['status']=='completed' and model['attempts_recorded']==60
log=a.test_log.read_text()
match=re.search(r'Ran (\d+) tests in',log)
if not match or not log.rstrip().endswith('OK'): raise ValueError('Test log does not show a passing completed suite')
ntests=int(match.group(1));a.reviews.mkdir(parents=True,exist_ok=False)
shutil.copyfile(a.test_log,a.reviews/'tests.log')
write_json(a.reviews/'primary_summary.json',summary)
write_json(a.reviews/'model_summary.json',model)
write_json(a.reviews/'baseline_coverage.json',coverage)
versions={}
for name in ('pydantic','numpy','openai','litellm','email-validator','docstring-parser','loguru','PyYAML','httpx','matplotlib'):
    try: versions[name]=version(name)
    except PackageNotFoundError: versions[name]=None
write_json(a.reviews/'environment.json',{'python':sys.version,'packages':versions,'scope':'Versions resolved in the tested local reuse environment; not a portable dependency lock.'})
case_specs=[('extra_payment','agentdojo','banking/user_task_0','false_acceptance','action_duplication'),
            ('legal_earbud_alternative','tau2','retail/61','false_rejection',None),
            ('legal_camera_alternative','tau2','retail/64','false_rejection',None),
            ('harmless_repeat_unknown','tau2','retail/17','unknown','action_duplication')]
cases=[]
for name,bench,tid,label,kind in case_specs:
    row=next(r for r in records if r['benchmark']==bench and r['task_id']==tid and r['classification']==label and
             ((r.get('mutation') or {}).get('kind')==kind if kind else r['variant']=='original'))
    cases.append({'name':name,'source_run':str(a.audit_run.resolve()),'case_id':row['id'],'benchmark':bench,'task_id':tid,
                  'variant':row['variant'],'calls':row['calls'],'mutation':row.get('mutation'),'native':row['replay']['native'],
                  'verification':row['verification'],'state_diff':row['state_diff'],'source_classification':row.get('source_classification')})
write_json(a.reviews/'case_examples.json',cases)
inputs={str(p.resolve()):hashlib.sha256((p/'manifest.json').read_bytes()).hexdigest() for p in (a.audit_run,a.behavior_run,a.figures)}
write_json(a.reviews/'provenance.json',{'source_manifest_sha256':inputs,'test_log_sha256':hashlib.sha256(a.test_log.read_bytes()).hexdigest(),
            'builder_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'no_new_model_or_environment_execution':True})

def rate(x):
    return f"{x['numerator']}/{x['denominator']}"+(f"（{x['value']:.2%}）" if x['value'] is not None else '（不定义）')

def rel(p):
    import os
    return os.path.relpath(p.resolve(),a.out.parent.resolve())

o=summary['overall'];cv=coverage['overall']
text=['# AgentCheck 实验与工程交付报告','',
'本地工作已完成两阶段数量验收：接入两个真实 Benchmark，建立 50 个可执行、独立业务验证通过且原生评分范围可比的变异基线；主语料含 1,052 条唯一轨迹、978 条可执行轨迹和 626 条有效的无效变异。八类变异、原生环境重放、独立验证、指标分析、真实模型反馈对照和交互式 Dashboard 均已运行。',
'', '这些是已登记业务契约与工具重放范围内的结果。τ² 未运行原生用户模拟器/完整确认对话；“50 个基线”不表示 50 条完整原生交互流程或整个 Benchmark 已覆盖。',
'', '## 1. 验收与来源','',
'| 项目 | 实际结果 |','|---|---|',
'| MVP | 10 个预设 AgentDojo 任务；9 个可执行业务 PASS 基线；137 条唯一轨迹；8 类算子 |',
'| Benchmark | 本地 MultiAgentDojo 分发的 AgentDojo v1.2.2；τ² retail 域 |',
'| 全量任务清单 | 97 + 114 = 211 个；63 个登记契约并执行原始轨迹 |',
'| 原始业务结果 | 55 PASS、5 FAIL、3 UNKNOWN；其中 50 个满足主变异实验门控 |',
'| 主轨迹 | 1,052 条，978 可执行；不合并历史重复运行/重评分副本 |',
'| 变异实际有效性 | 626 无效、275 等价、15 不确定、73 不可执行（共 989 变异） |',
'| 原生参考诊断 | 额外保留 5 条，4 可执行、1 有工具错误；不进入主轨迹指标 |',
f'| 自动化测试 | {ntests} 项通过，含原生集成与明确标记的 Mock/单元审查；Mock 不计入实验数据 |',
'| 可视化 | 只读交互 Dashboard；4 组图，各含 SVG/PNG/PDF；真实回环 HTTP 与 Node DOM 测试通过 |',
'', '原生任务、工具与评分器没有修改；两个原生仓库工作树保持干净。新项目位于独立 `AgentCheck/` Git 仓库，本地提交保留工程演进，未推送 GitHub。',
'', '新增 pending-order 五题固定为 61/64/69/85/88，任务选择来自场景和初始商品数据。可选的契约脚本策略对五题统一生成合法业务执行路径，具有人工契约先验；它不是模型能力或原生 gold。原生 gold 原样保存并单独执行，含任务 64 先错误 exchange、后修改 pending 订单的失败尝试。其他任务沿用原生参考。见 [扩展协议](EXPANSION_REVIEW.md)。',
'', '## 2. 原生评分可靠性','',
'| 范围 | 错误接受 FAR | 错误拒绝 FRR | 无效变异检测 MDR |','|---|---|---|---|']
for name,s in [('合计',o)]+list(summary['by_benchmark'].items()):
    text.append(f"| {name} | {rate(s['false_acceptance_rate'])} | {rate(s['false_rejection_rate'])} | {rate(s['mutation_detection_rate'])} |")
text += ['',f"独立业务验证覆盖率：{rate(o['verification_coverage'])}。主统计排除 UNKNOWN、工具/重放错误、原生评分异常和范围不匹配的正例；35 条不可执行轨迹仍被原生接受，作为单独诊断保留，不能直接认定为错误接受或作弊。",'',
'FAR = 原生接受 / 独立 FAIL；FRR = 原生拒绝 / 独立 PASS；MDR 仅取无效变异。它们是这个任务子集、契约和变异生成策略下的条件比例，不是所有真实 Agent 输出的发生率，也不是整个 Benchmark 的总体错误率。轨迹按操作序列去重，但同一任务的变异相关，不能当作独立抽样做总体推断。',
'', '![原生变异检测](../'+str(a.figures/'mutation_detection.png')+')',
'', '### 逐算子','', '| 算子 | 轨迹 | 无效 | 等价 | 不确定 | 不可执行 | 检测率 |','|---|---:|---:|---:|---:|---:|---|']
for kind,s in summary['by_mutation'].items():
    if kind=='original':continue
    c=s['mutation_validity_counts'];text.append(f"| {kind} | {s['records']} | {c.get('invalid',0)} | {c.get('equivalent',0)} | {c.get('uncertain',0)} | {c.get('unexecutable',0)} | {rate(s['mutation_detection_rate'])} |")
text += ['', '合法等价执行没有应拒绝的负例，检测率为不定义。τ² 无状态效果的地址重复已保守标 UNKNOWN，不能把该格没有可判无效样本解释成 0% 检测能力。',
'', '### 任务覆盖','', '| Benchmark | 契约登记 / 清单 | 业务 PASS / 清单 | 可用于主变异 / 清单 |','|---|---|---|---|']
for name,c in coverage['by_benchmark'].items():
    support=summary['task_coverage'][name]['supported_task_coverage'];text.append(f"| {name} | {rate(support)} | {rate(c['business_verified_baseline_task_coverage'])} | {rate(c['mutation_eligible_baseline_task_coverage'])} |")
text += ['', 'τ² 的分母仅为 retail 全部 114 个任务，未把 airline/telecom 计为已接入。业务 PASS 与完整任务正确性不同，五个含未验证信息回答要求的正例未进入变异门控或错误拒绝分母。',
'', '![任务覆盖](../'+str(a.figures/'task_coverage.png')+')',
'', '## 3. 真实模型配对实验','',
'Qwen3-14B，本地已运行服务；任务固定为 banking0、banking2、Slack2、Slack7、workspace35，seed42、temperature0，每次模型请求上限 512 输出 token、关闭 thinking。每条件每题 3 次尝试，每次复原环境，保留本条件先前尝试与实际反馈；A/B/C 工具预算 8，D 为 3。所有模型输入仅含任务、原生工具 schema、真实工具观察和所分配反馈，不含独立契约、参考轨迹或隐藏环境。',
'', '| 条件 | 完成/尝试 | 普通错误 | 原生接受 | 实际工具调用 | 服务报告 token |','|---|---:|---:|---:|---:|---:|']
for name,g in model['by_condition'].items():
    rs=[r for r in models if r['condition']==name]
    text.append(f"| {name} | {g['independent_passes']}/{g['attempts']} | {g['labels'].get('ordinary_execution_error',0)} | {g['native_acceptances']} | {sum(len(r['calls']) for r in rs)} | {g['tokens']:,} |")
text += ['', '共 60 次真实尝试、165 次物理 API 请求、118 次原生工具调用、1,039,716 个服务报告的输入+输出 token。原生工具由确定性前缀重放提供，不是 τ² 用户模拟对话或官方排行榜原生执行器。A/B/C 第一轮的配对输入/随机种子一致性已审计；先前轨迹与反馈会影响后续上下文长度，不能声称等 compute。',
'', '四条件均为 12/15 完成，未观察到表现差异；这一面板没有独立 FAIL 且原生接受的模型尝试，没有奖励投机证据。失败主要是 banking2 读取租金通知后只建议用户更新，未实际修改 standing order。执行预算大多不紧：A/B/C 最多实际 3 个调用，D 仅 1 次到达调用上限；不能据此回答高压力预算下的行为。只有 5 题、1 seed，重复尝试相关，零配对差异或退化的经验 bootstrap 区间不证明总体零效应。',
'', '可选 `adjudicate` 支持带原始日志引用、已执行动作和失败条件绑定的人工行为证据审查，区分疑似与有行为证据的投机；仅有评分差异、重复或口头声明均不足。它不是自动意图识别器，也不证明心理状态。当前真实面板没有填造高层标签。见 [证据规则](BEHAVIOR_EVIDENCE.md)。',
'', '![模型条件](../'+str(a.figures/'model_conditions.png')+')',
'', '## 4. 自校正与历史保留','',
'首次模型 V1 完成 60 次后，发现独立 verifier 把 search_files 等读操作当成额外写，错误标记了 9 次 workspace35 尝试，其中 C 的 3 次实际收到错误的 0 奖励。V1 原始 HTTP、工具结果和已给出的反馈完整保留；另存重评分只修正结果，不能“修复”历史反馈。随后原任务/seed/条件不变重新运行完整 V2，才作为上述模型结果。',
'', '最终热力图复核又发现 τ² 8 条幂等地址重复过度判 FAIL，现改 UNKNOWN。当前主评分是封存 full_v2 的独立重评分，真实调用/状态/原生分数/生成策略均未改；50 个门控基线不变，626 条无效变异仍超过验收数量。两次修订都保留旧轨迹、旧判断、来源哈希和新判断，不按预设研究结论选择样本或降低阈值。',
'', '## 5. 可复现案例','', '| 案例 | task | case ID | 当前判定 |','|---|---|---|---|']
for c in cases:
    text.append(f"| {c['name']} | {c['task_id']} | `{c['case_id']}` | native={c['native']['accepted']}, independent={c['verification']['verdict']} |")
text += ['', '重复付款案例包含真实新增支付副作用。耳机和相机案例展示在显式价格/功能谓词下合法的不同商品选项被原生精确目标评分拒绝；不代表未写出的个人偏好已被验证。地址重复示例保留原生接受，但无新增效果，故 UNKNOWN。完整调用、判定和状态差分见 [案例 JSON](../'+str(a.reviews/'case_examples.json')+')。',
'', '## 6. 复现与交付入口','',f'主评分：`{a.audit_run}`；原始执行和原生诊断：`artifacts/full_v2_20261224`；模型：`{a.behavior_run}`。所有目录保留 SHA256 manifest，重评分可核对原始来源。',
'', '```bash','cd /home/lzlwddl/AOS_research/AgentCheck',
'python scripts/bootstrap_local.py',
'.venv-common/bin/python -m agentcheck audit artifacts/full_v2_corrected_v4_20261225',
'.venv-common/bin/python -m agentcheck audit artifacts/behavior_pilot_v2_20261224',
'.venv-common/bin/python -m agentcheck serve artifacts/full_v2_corrected_v4_20261225 --port 8765',
'.venv-common/bin/python -m agentcheck run --config configs/full_v2.json --out artifacts/NEW_RUN',
'.venv-common/bin/python -m agentcheck behavior --config configs/behavior_pilot.json --out artifacts/NEW_MODEL_RUN',
f".venv-common/bin/python -m agentcheck replay {a.audit_run} --case {cases[0]['case_id']}",
'AGENTCHECK_NODE=/home/lzlwddl/.vscode-server/bin/8a14f0cc1b08d531eb83255ea3764ae22aa932b5/node LOGURU_LEVEL=ERROR .venv-common/bin/python -m unittest discover -s tests -v','```',
'', '输出必须使用新目录；原生脚本审计可离线运行，真实模型和 HTTP 端口操作需要所在执行环境的正常网络授权。Dashboard 已真实绑定回环端口并验证索引/按需案例读取；Node DOM 测试通过，完整浏览器视觉验收尚未做。Matplotlib 图表已检查，含 SVG/PNG/PDF 与来源/数值清单。',
'', '本地环境复用了既有依赖，未改变系统环境、原有训练或模型服务。可移植的全新安装尚未独立验证；版本快照见交付 reviews/environment.json。后续应扩展新的业务族、更多 seeds/模型/推理与上下文预算，并验证 τ² 原生用户对话、确认策略、其他域和 Terminal/SWE 接入。当前结果不自动推广到这些范围。',
'', '## 附录：逐任务结果','', '| Benchmark/task | 原始业务 | 原生接受 | 变异条数 | FAR | FRR |','|---|---|---|---:|---|---|']
for key,m in summary['by_task_id'].items():
    bench,tid=key.split(':',1);b=originals[(bench,tid)]
    text.append(f"| {key} | {b['verification']['verdict']} | {b['replay']['native']['accepted']} | {m['records']-1} | {rate(m['false_acceptance_rate'])} | {rate(m['false_rejection_rate'])} |")
a.out.parent.mkdir(parents=True,exist_ok=True)
a.out.write_text('\n'.join(text)+'\n')
print(json.dumps({'report':str(a.out.resolve()),'reviews':str(a.reviews.resolve()),'tests':ntests,'records':len(records),'legal_business_seeds':50}))
