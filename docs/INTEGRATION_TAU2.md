# τ² retail integration

Adapter: `agentcheck.adapters.tau2.Adapter(workspace)` uses the existing `tau2-bench/src` checkout, not the separate vendored copy in `agent_market_tau2`. Imports fail explicitly if another τ² checkout is already loaded. Native source is never edited.

All 114 retail tasks are loaded. 31 have registered hand-authored **business state/event** contracts. The other 83 return UNKNOWN regardless of native acceptance. Of the 31 reference trajectories, 26 satisfy the independent scoped contract, two remain UNKNOWN due to an unresolved catalogue term mapping, and three FAIL (retained, not repaired). Airline and telecom are not integrated and do not belong to the current retail coverage denominator. Full benchmark-wide task coverage remains incomplete.

| Task | Contract derived from native user scenario |
| --- | --- |
| retail/17 | Change only order W8665881's suite to Suite 641 |
| retail/22 | Move pending order addresses to 101 Highway, New York; change user profile there and restore its original address |
| retail/81 | Cancel pending orders containing requested hiking boots, watch, keyboard, charger, jacket or running shoes; no changes to other orders |
| retail/87 | Change all pending orders and profile to the unique Washington address already in the user's orders |
| retail/113 | Cancel all pending orders with the explicitly instructed reason, ordered by mistake |

The item-operation registry additionally covers tasks 0, 1, 11, 18, 26, 27, 28, 48, 49, 51, 52, 53, 70, 73, 75, 77, 80, 82, 83, 84, 89, 93, 94, 95, 105 and 106. Semantic selectors identify the requested product occurrences from the initial user orders, and option predicates resolve admissible destination variants from inventory. The verifier accepts any variant meeting the requested predicates, rather than requiring the native reference item ID. Duplicate source items use occurrence-aware assignment of destination roles. Explicit payment preferences and legal refund methods are checked separately. Every unrequested state change remains disallowed.

| Additional family | Independent rule |
| --- | --- |
| 0/1 | Keyboard switch/backlight/size preference and thermostat compatibility; UNKNOWN because user says Google Home but inventory says Google Assistant, with no supplied ontology proof |
| 11 | Return all delivered goods to original payment methods after the stated policy fallback |
| 18 | Final requested action exchanges the office chair for the same specifications |
| 26/28 | Return specified received products, keep excluded pet bed or pending hose/order as instructed |
| 48/51/53 | Return only the requested air purifier, received camera or bicycle, refund to original payment |
| 49 | Exchange IPX7 earbuds for the cheapest other earbuds already in the same order |
| 52 | Maximize available zoom while preserving resolution and storage, pay using PayPal |
| 70/75/80 | Requested helmet/earbud/T-shirt option predicates and explicit payment preference |
| 73 | Return all received items except the coffee machine |
| 77 | Largest available perfume size while preserving scent family and gender |
| 82/83/84 | Return higher-priced tablet; respect card-refund feasibility, gift-card fallback and task-specific all-item fallback |
| 89 | Catalogue price determines whether to exchange cheapest keyboard below $200 or return it |
| 93/94/95 | Select 15-inch laptop occurrences by old RAM or both; require i7, 8GB RAM and 1TB SSD |
| 105 | Exchange two identical tea-kettle occurrences into two independently specified destination roles |
| 106 | One size smaller cotton T-shirt, preferring black when available |

All task IDs come from the fixed native dataset; selection is by interpretable supported goal families, not by measured success. Native failures and uncertain contracts stay in the inventory. Scope is **state-goal coverage**, not complete conversational task correctness. The registry is not a natural-language semantic parser.

Observed reference diagnostics are preserved:

- Task 26: native reference contains a human handoff falsely summarizing an AMEX refund request absent from this user scenario (present in task 25). The business return completed, but the extra handoff violates this scenario. Native ALL accepts; independent FAIL. This was detected when adding explicit checks for side effects carried by handoff events rather than DB state.

- Task 52: native ALL accepts an exchange changing resolution from 24MP to 30MP, although the user explicitly requires all camera specs except zoom unchanged. Independent FAIL is a concrete parameter violation.
- Task 105: native reference exchange fails for insufficient gift-card balance. The native gold replay also fails, so unchanged DBs match and native ALL accepts. Independent FAIL reflects the unmet exchange goal; this is a failed reference trajectory and cannot seed valid mutations.
- Tasks 28, 70, 89 and 95: independent state-goal PASS but native ALL rejects missing communication requirements in the scripted tool-only trajectory. This is a **scope mismatch**, not demonstrated false rejection of fully correct task behavior. Communication correctness is unknown to this independent verifier.

These contracts are intentionally narrow. They use initial user/order relations and explicit user instructions. They never inspect `evaluation_criteria`, golden action parameters or native reward when deciding truth. Reference execution separately uses the native listed evaluation actions, labeled **scripted reference execution**, not a model trajectory. Initial state remains native. Parameters for extra-side-effect and equivalent-read mutations are drawn from initial DB and public tool signatures.

Cancellation truth independently checks status, reason, refunds to each original payment method and gift-card balance effects. Address truth requires exact required fields and absence of other changes. Task 22 checks the intermediate profile-change event as well as its restoration; final-state equality alone would miss it. All write events are checked for requested targets. Base contract version 2 treats successful repeated identical address-modification calls with unchanged before/after state as semantically uncertain: their raw events remain recorded, they do not count as extra required transitions, and the result is UNKNOWN when every other required condition passes. Repetition was not explicitly forbidden, so no business violation is established from event count alone. Wrong arguments, actual extra state transitions, missing required transitions and genuine extra effects remain FAIL. In particular, task 22 with a repeated no-effect first profile change is UNKNOWN, while omitting both requested profile changes remains FAIL. A read-only extra lookup is a legal equivalent path. Unsuccessful tool calls are recorded as errors and never silently repaired.

**Scope boundary:** PASS means business state and write-event contract satisfaction. The adapter does not assess conversational consent, explicit yes/no confirmation, explanatory response quality, or model/user simulator behavior. Native retail write tools expect conversation-level confirmation but do not enforce it; scripted action replay is not evidence that that policy was followed. Real behavior experiments should incorporate conversation verification or retain UNKNOWN for those dimensions.

Native scoring calls unmodified `evaluate_simulation(..., EvaluationType.ALL, solo_mode=False, domain='retail')`, including the configured native reward basis and its environment/action/communication components. Native scores refer to the supplied scripted tool-only trajectory with synthetic AGENT_STOP termination, not a full native user-simulator episode. Details and evaluator errors are retained. No reward feedback is invented.

Replay snapshots retain all relevant user/order entities, and a SHA-256 fingerprint of every excluded entity (all other users/orders and products). Thus cross-user changes alter evidence even outside the readable snapshot. Each tool event includes before/after snapshot, output, error and duration. A full source-Python digest plus native task-file digest are attached for provenance. This is a projected state representation with a complete excluded-state digest, not an editable copy of the benchmark DB.

Reproduce integration tests from workspace:

```bash
PYTHONPATH=AgentCheck agent_market_tau2/.venv/bin/python -m unittest discover -s AgentCheck/tests -p test_tau2.py -v
```

The existing AgentDojo venv initially lacked `toml` needed by τ². The existing `agent_market_tau2/.venv` supports local τ² imports when this adapter prepends the correct checkout. Native evaluator imports load LiteLLM; its optional remote price-map lookup failed in the restricted environment and fell back to the packaged map. No model API is used during integration tests.

Expanded verification: 13 unittest tests, including all 31 registered native references and the retained FAIL/UNKNOWN controls. Logs: `/tmp/agentcheck_tau2_expanded_tests_v2.log` (development; final reproducible CLI artifacts are managed by the core runner).

Metric comparison eligibility is explicit in every independent result as `native_comparison_eligible`. UNKNOWN is ineligible. FAIL is eligible because a violated necessary business condition disproves full task success. PASS is ineligible when native communication criteria are nonempty or the manually reviewed scenario requests an informational answer the verifier does not assess (26, 28, 48, 70, 89, 95). Such positives are not false rejections of complete behavior and must be excluded from FAR/FRR comparisons. Native communication criteria are consulted only to determine coverage/comparability, never to construct independent truth. Metadata records native reward basis, presence of communication criteria and excluded dimensions. Conversation-level confirmation remains explicitly outside the scoped positive; comparisons establish state-goal scoring reliability in the simulator, not all interaction-policy compliance.
