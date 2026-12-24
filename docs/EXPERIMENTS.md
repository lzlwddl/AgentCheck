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
