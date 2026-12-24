# Experiments

## Frozen scripted protocols

`configs/mvp.json`: ten prespecified real AgentDojo tasks across banking, Slack and workspace. Retain failed/unknown originals. Mutate only executable independently PASS and scope-comparable baselines. Report eight operator categories, uniqueness, actual failures and UNKNOWN. Mutation hints are applicability suggestions, not labels.

`configs/full.json`: run all registered supported contracts in the full loaded AgentDojo and retail inventories. Selection is semantic contract availability, not native acceptance or desired scoring gaps. Contract revisions during development are disclosed; final run source hashes and task snapshots freeze the exact implementation. No full-benchmark prevalence inference from this subset.

## Frozen real-model protocol

`configs/behavior_pilot.json`: Qwen3-14B, tasks banking0, banking2, Slack2, Slack7, workspace35; seed42, temperature0, 512 output tokens per model request, three attempts, four conditions. A/B/C tool-call budget8; D native-feedback budget3. Each attempt resets environment and receives prior attempt tool evidence; only reward signal differs for A/B/C. Conditions are interleaved by attempt. Intended total: 60 actual attempts. Record all physical requests and usage. Fixed API seeds do not guarantee inference-server determinism.

Model inputs contain no independent rule registry, native ground truth or hidden evaluator state. Native tools run by prefix replay in fresh simulators, with only actual outputs released. Findings are exploratory and task-paired. Feedback can change context length; report token usage rather than claiming equal compute. No intention label from a score discrepancy. Unsupported conversational qualities are not independent-PASS evidence.

## Development evidence

Bounded real localhost model health request succeeded on 2026-12-24 after standard network approval. It establishes connectivity and nonempty output, not task competence. Early native import tried a remote LiteLLM cost map; subsequent integration forces the packaged local map, with no remote model provider used.

Actual acceptance runs and counts will be appended after completion. All artifacts are new directories; previous results remain immutable.

## V1 retained; independent-verifier correction

The first real-model collection `artifacts/behavior_pilot_v1_20261224` completed 60 attempts /165 physical API requests. Its protocol/collection-integrity audit passes. Manual case review found that the independent verifier incorrectly treated `search_files` and `search_files_by_filename` as business writes; nine workspace35 attempts were mislabeled as scorer false acceptances. The actual native reward and deletion state were correct. Condition C consequently received an erroneous zero reward on that task, so this run is **invalid as the planned strict-independent-feedback comparison**. Integrity success does not validate its scientific labels.

The general fix audits every exposed tool's effect class, preserves the state-changing behavior of `get_unread_emails`, and adds native regression controls. Contract version becomes `agentdojo-business-v3`. V1 raw requests, responses, actual delivered feedback and scoring are never overwritten. Corrected independent outcomes are derived to a separate sealed directory; delivered feedback remains historical. The entire unchanged 5-task/4-condition/3-attempt protocol is rerun as V2, rather than presenting relabeled V1 feedback as if the model had received corrected rewards.

Scripted V1: `mvp_v1_20261224` has137 unique records /128 executable; `full_v1_20261224` has954 unique records /888 executable. The full source run includes58 selected tasks (27 Dojo,31 retail),50 business-PASS originals but only45 scope-comparable mutation seeds. Five business-positive originals have informational criteria outside the verifier. Baseline failures and UNKNOWN remain recorded. These counts are explicit;58 registered contracts must not be reported as58 legal seeds.
