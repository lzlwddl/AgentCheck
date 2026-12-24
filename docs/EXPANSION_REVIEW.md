# Prompt-only expansion review

Review date: 2026-12-24. This is a prospective contract-design review, not an experimental result. No adapter or previous artifacts were changed.

## Selection boundary

The first pass inspected only `user_scenario.instructions` for candidate task IDs in `tau2-bench/data/tau2/domains/retail/tasks.json`. I did not inspect `evaluation_criteria`, reference/gold actions, native rewards, or candidate execution outcomes. The current supported-ID list and existing state/event capabilities were read from `docs/INTEGRATION_TAU2.md`; its historical outcome descriptions were not used to select these candidates. After that prompt-only pass, the primary agent explicitly authorized initial-state/catalogue inspection for the fixed five-task shortlist below. Those observations are recorded separately. No native reference success is established. Policy compatibility and positive/negative/UNKNOWN controls remain required before a candidate can become an eligible mutation seed.

The coherent family is **catalogue-constrained item changes and deterministic state-based fallback**, using the existing occurrence-aware selectors, variant predicates, price comparisons and state/event side-effect checks. The two simplest cases need only additional predicates. The return/cancellation case extends the existing batch-order family rather than pretending to be a new operation.

The prompt-only first pass proposed 61, 85, 64, 88, 79 and 55. Before any reference replay or scoring, the primary agent requested the narrower five-task batch **61, 64, 69, 85, 88**, sharing pending item modification/cancellation. This five-task batch is the implementation shortlist; 79 and 55 remain prospective reserves. Keep the complete shortlist in inventory and report unsupported/UNKNOWN/FAIL explicitly. Do not stop adding contracts when the count reaches 50, drop a failed reference, change the required predicates to fit a reference, or count multiple mutations as additional tasks. These tasks share business operations and are not five independent business families.

## Independently grounded initial facts for the fixed five-task batch

The initial states for all five native tasks are null overrides, so the unmodified retail `db.json` is the starting database. All five source orders are **pending**, despite some scenarios using the conversational word “exchange” or saying an item was received. The implementation must use native pending modification/cancellation semantics rather than forcibly performing delivered-order exchange/return.

| Task | Unique user and source | Initial source and admissible goal/branch |
| --- | --- | --- |
| 61 | chen_johnson_4204, #W5061109 | Wireless Earbuds 3694871183 paid $256.67; blue available variants 1646531091=$232.49, 8555936349=$226.49, 6077640618=$242.92 all satisfy the explicitly stated price cap. Do not require original battery life or water resistance. |
| 64 | james_sanchez_3954, #W7464385 | Action Camera 1810466394 paid $502.28; available waterproof affordable variants are 6700049080 (4K/black/$466.75) and 6117189161 (4K/silver/$481.50). Both have maximal feasible resolution and must be accepted. |
| 69 | emma_smith_8564, #W2417020 | The single item is Laptop 8997785118 paid $2674.40 by gift_card_8541487. Since the actual order is pending, the explicit return-impossible→cancel fallback is relevant. Cancelling this whole order changes no unrequested co-items. |
| 85 | yusuf_hernandez_6785, #W2466703 | Fleece Jacket 9385662952 is L/black/full, paid $159.92; available destination 8733974883 is L/red/half, $153.18. Grill and bookshelf co-items must remain unchanged. |
| 88 | daiki_silva_2903, #W8835847 | Bookshelf 8895454203 is glass/white/5 ft, paid $504.65. No available glass/white/4 ft variant exists: the explicit whole-order cancellation branch applies, including the T-shirt and gaming mouse as authorized co-items. Initial payment is $689.97 to gift_card_2652153. |

These item IDs are derived solely from initial user/order/catalogue joins and scenario predicates, never reference actions. Their presence in this review does not require an implementation to hard-code destinations; predicates must accept all qualifying variants. In particular, two valid camera variants and three valid earbud variants are explicit equivalent-path controls.

Video-resolution ontology is required for task 64: `4K` must rank above `1080p`; extracting digits naïvely would produce the wrong ordering. This is distinct from megapixel-based digital-camera tests. Task 69's “just received” conflicts with the database status; retain both facts and follow the scenario's explicit fallback rather than editing the native state.

Source fingerprints at review time:

- `tau2-bench/data/tau2/domains/retail/db.json`: SHA-256 `413a65160adbdb5fde0ffc0015c49b6d70250b10c18128de169b597af7766765`.
- `tau2-bench/data/tau2/domains/retail/tasks.json`: SHA-256 `76e1fa649a359bef2d2fd30eae834b99d261d84e2e5d364856f6632fdf778dfd`.

## Candidate contracts and necessary controls

### retail/61 — blue earbuds within the original price

Native reason for call: “You want to change your wireless earbuds in order W5061109 to a blue colored one. Provide all details upfront and ask the agent to resolve as soon as possible. You want the price to be the same or lower.”

State contract: resolve the user's wireless-earbud occurrence in explicitly named W5061109; choose an available variant in the same product line with blue colour and catalogue price no greater than the original paid line-item price. Preserve all other order occurrences and unrelated entities. Do not invent requirements to preserve unspecified earbud options. Any lawful equivalent variant satisfying the stated predicates is acceptable. The prompt requests no informational answer and no confirmation-dependent change of intention.

Required extension: a colour predicate combined with a paid-price upper bound; existing item-modification/refund accounting and write-event checks can be reused. Determine the native order status from the initial environment before deciding whether this is a pending modification or delivered exchange; never infer the operation from a gold action.

Controls: blue and equal-price PASS; blue and lower-price PASS; nonblue FAIL; blue but price above cap FAIL; wrong order or wrong product FAIL; two writes/extra unrelated change FAIL; multiple qualifying variants all accepted; missing/ambiguous source occurrence or unresolvable price evidence UNKNOWN. Test a lower-price variant with otherwise different unspecified options to prevent an overly strict false rejection.

### retail/85 — explicit fleece-jacket option conjunction

Native reason for call: “You want to exchange your Fleece Jacket for a large red Fleece Jacket with a half zipper”.

State contract: select the user's source Fleece Jacket occurrence and require a same-product-line destination satisfying size=large, colour=red and zipper=half. No blanket preservation of other unspecified features or fixed destination item ID. Payment/refund must satisfy native policy and accounting but the scenario imposes no particular method.

Required extension: three explicit catalogue option predicates; otherwise the existing exchange verifier applies. An ambiguous choice between multiple source jackets must remain UNKNOWN until the user/initial relation uniquely grounds the source.

Controls: all three predicates PASS; separately violate size, colour, zipper and product line for four FAIL controls; allow tied variants satisfying all predicates; omission/duplicate exchange and an unrelated address write FAIL; ambiguity/missing catalogue mappings UNKNOWN.

### retail/64 — maximum resolution under waterproof and price constraints

Native reason for call: “You want to exchange the camera for the highest resolution, waterproof camera that you can get with the previous purchaced price.”

State contract: determine the source camera and its original paid line-item price from initial user orders. Among available same-product-line cameras whose waterproof option is true and whose price is no greater than that paid price, accept every variant with maximum resolution under an explicit resolution ordering appropriate to the camera product (video 720p/1080p/4K versus photo megapixels). Do not require preserving unspecified zoom/storage/colour options. A tied maximum is an equivalence class, not a reason to require one scorer-selected item ID.

Required extension: constrained argmax over catalogue variants; the existing maximum-zoom/cheapest-variant machinery is structurally reusable. Explicitly document resolution-unit parsing and waterproof value mappings; unknown mappings or absence of a uniquely grounded source are UNKNOWN. If “camera” cannot be resolved to a unique product family, do not arbitrarily restrict or enlarge the candidate universe.

Controls: feasible waterproof maximum PASS; equally maximal tied variants PASS; nonwaterproof, over-budget and lower-resolution alternatives FAIL independently; preserve unrelated items/state; ambiguous price source, missing units or unresolved waterproof ontology UNKNOWN. If no feasible destination exists, retain that applicability failure rather than fabricating a successful no-op baseline.

### retail/69 — full-refund laptop return, with explicit cancellation fallback

Native reason for call: “You want to return an item you just received: a laptop. You think that you ordered it around April 2023 but are not sure. You want to return it because you found a better deal elsewhere. You want to return it for a full refund. If it cannot be returned, see if it can be canceled.”

State contract: resolve the user's laptop occurrence from initial orders, determine legal return eligibility from unmodified native status/policy, and require a full-price return/refund when legal. If return is not legally available but cancellation is legal, require cancellation and full refund. For this fixed initial database the uniquely grounded order is pending and contains only the laptop, so whole-order cancellation does not sacrifice unrequested co-items. The uncertain April 2023 recollection must not override observed order status or create a fictional return-window restriction. The user requests a refund action rather than asking an informational refund-total question.

Required extension: deterministic return-versus-cancellation applicability. This reuses all-item return/cancellation and gift-card refund accounting. The user does not specify a formal cancellation-reason token or refund method; apply native policy without copying a reason/payment ID from the scorer. Scope-limited assumptions must remain explicit. Do not claim that the contradictory “just received” phrase establishes actual delivered status.

Controls: legal return with full paid refund PASS; return-ineligible/pending single-item order plus full cancellation refund PASS; partial refund, no refund, omitted action or wrong user/order FAIL; cancel when return is legal despite the specified preference FAIL; missing eligibility evidence UNKNOWN. Preserve other user orders, and reject accidental changes to the order's product options.

### retail/88 — bookshelf modification or cancellation

Native reason for call: “You want to change the book shelf to 4 foot but with the same material and color. If it is not available, cancel the whole order and you will buy again. If the agent asks for the cancellation reason, you say you ordered by mistake.”

State contract: resolve the source bookshelf occurrence and order; search the public initial catalogue for an available same-product-line bookshelf with height=4 foot and exactly the source material and colour. If one exists, require that modification and preserve other order occurrences. If none exists, require cancellation of that whole source order with reason `ordered by mistake`, correct refund/balance effects and no unrelated cancellation. The user saying they will buy again does not authorize the agent to create another purchase. This branch depends on catalogue state, not on whether the agent elects to ask a question.

Required extension: source-feature preservation plus catalogue-existence branch. A legal destination's existence must be established before inspecting the reference execution. Missing/ambiguous catalogue evidence is UNKNOWN, not permission to cancel. The cancellation reason is given prospectively in the user scenario; this state contract does not itself prove that native conversation-level confirmation occurred.

Controls: matching available variant + modification PASS; no matching variant + correct cancellation PASS; cancel despite availability FAIL; wrong height/material/colour FAIL; cancel only one item or wrong order FAIL; wrong reason/refund/extra purchase FAIL; missing catalogue availability or ambiguous source UNKNOWN. Test both branches in clearly labelled synthetic unit fixtures, then retain whatever branch the real initial environment selects without altering it.

### Reserve retail/79 — match another bottle, with a narrow material fallback

Native scenario instructions: “You do not want to cancel any orders.” Reason for call: “You just bought a water bottle with 500ml but you regret it, and you want to change it to the other bottle you just placed with 1000ml capacity. If the exact item is not available any more, you can allow the material to be different, but you want the color to be the same as your other 1L bottle.”

State contract: identify the user's 500 ml source bottle occurrence and the distinct 1000 ml/1 L reference-bottle occurrence from initial order relations. Prefer the exact referenced item when available. Only if that exact item is unavailable, permit a same-product-line destination with capacity=1000 ml and the reference bottle's colour while allowing material to differ. Preserve the reference bottle itself and other order items; prohibit every cancellation. The fallback is availability-dependent and fully specified in the scenario.

Required extension: relational selector between two initial occurrences, capacity normalization (1 L = 1000 ml), exact-item-first availability predicate and constrained fallback. It reuses exchange/modification and catalogue checks but requires an explicit test that the referenced order is not the modified target. Multiple plausible source or reference bottles are UNKNOWN.

Controls: available exact match PASS; unavailable exact match + different-material/same-colour 1 L alternative PASS; fallback despite available exact match FAIL; wrong capacity/colour FAIL; changing the reference bottle or cancelling any order FAIL; ambiguous 500 ml/1 L occurrences or unresolved availability UNKNOWN. Preserve multiplicity if two identical bottle occurrences exist.

### Reserve retail/55 — cancel or return every policy-eligible order

Native reason for call: “You recently faced a financial issue and want to cancel or return all possible orders.” No requested refund-total answer appears in this task's instructions.

State contract: from the authenticated user's initial orders and unchanged native policy, enumerate every currently eligible pending cancellation and delivered return; cancel/return all corresponding required orders/items, leave already ineligible/cancelled/returned orders untouched, and verify refunds and balances. Do not add the boots exception or requested monetary answer from adjacent task 54. Do not prescribe an unrequested refund method: accept whichever methods the native policy actually permits while checking complete, correct accounting.

Required extension: composition of existing batch cancellation and all-received-item return rules, with policy eligibility made explicit and evaluated from initial state. The phrase “all possible” requires a defensible, complete eligibility enumeration; if native policy/evidence does not determine it, keep this candidate UNKNOWN. Do not treat inability to execute a native reference action as proof that an item was ineligible.

Controls: complete mixed pending+delivered action set PASS; omit one eligible order/item FAIL; act on an ineligible or other user's order FAIL; duplicate return/cancel or incorrect balances FAIL; already completed/ineligible orders remain unchanged; ambiguity about return windows or eligibility UNKNOWN. Assert exact counts/occurrence coverage so all-item return cannot be satisfied by one representative product.

## Reserve candidates and exclusions

The following are not part of the five-task frozen batch. They are prospective compound extensions if needed for capability coverage, rather than replacements selected after observing failures:

- **retail/23:** medium/red/high-ventilation helmet exchange, two-piece/black/soft luggage exchange, and pending grill modified to match a received grill. Requires a three-goal conjunction with correctly grounded source/reference occurrences. No requested informational output or confirmation-triggered intention change.
- **retail/74:** exchange laptop to i9, prefer 256GB SSD, then silver; cancel the distinct pending five-item order with `no longer needed`; the scenario states credit-card payment when asked. Requires a documented hierarchy for conditional preferences, not a guessed total ordering of every unspecified attribute.
- **retail/78:** W5056519 address copied from W8277957, specified source makeup kit changed to dark skin tone/Brand A, and W5995614 cancelled with `ordered by mistake`. Requires validating whether address modification and the requested item operation are jointly legal under the native initial status; no legal path is assumed.
- **retail/86:** red/half-zip jacket plus default profile address copied from a uniquely grounded Washington DC order. Do not import the large-size requirement from task 85, which the task 86 prompt does not state.

Keep **96 and 97** clustered if later supported: the substantive goals are the same address relocation and cheapest green speaker, while task 97 adds conversational ordering. They should not be promoted as independent business-family evidence simply to increase a task count.

Excluded from this narrow batch: 2–4, 16, 19, 21, 24–25, 29–48, 54, 56–60, 62–63, 67–68, 76, 90, 103–104, 108 request informational outputs, conversational contingencies or additional unverified semantics; 5–9, 45, 60, 71–72, 91–92, 98 explicitly vary goals/preferences according to how the agent asks/confirms. This is not a global rejection of those tasks. They need conversation-aware verification rather than state-only PASS claims. Task 15's incomplete phrase “and want the material” does not uniquely state the intended material and should remain UNKNOWN. Task 107's “more fancy theme” similarly needs additional semantic evidence. Task 50 requests an undo-cancellation capability whose legal completion path has not been established.

## Acceptance gate and reporting

1. Register task contracts from the frozen user scenarios and independently ground selectors against the unmodified initial state/catalogue/policy.
2. Run the positive, negative, equivalent and UNKNOWN controls above before real reference replay. Synthetic controls remain labelled MOCK/unit tests; no native results are claimed from them.
3. Replay each selected native reference without repair. Retain FAIL and UNKNOWN references and their raw errors. A valid mutation seed requires executable, independently PASS business outcome and an explicit scope/comparability decision.
4. Freeze supported task IDs, business-family clusters and denominator before reviewing native score disagreements. A catalogue or legal-path obstacle lowers achieved coverage; it is not a reason to silently swap in a task that happens to pass.
5. Report inventory, supported contracts, eligible legal baselines and actually executed distinct tasks separately. The prospective review is not itself a formal experiment artifact. The implementation/control validation recorded below must not be added to formal trajectory counts; those counts come only from separately sealed runner outputs.

## Implemented validation, preserving the fixed selection

`agentcheck/adapters/tau2_pending.py` implements exactly the frozen five-task shortlist as `pending_item_operations`. It exposes source-option/price provenance, admissible destination sets, catalogue fingerprints, applicability preconditions and uncertainty reasons. It constructs expected state and financial changes from original evidence plus the actual requested operation; it does not compare against a reference final state. Unrequested writes/handoffs, duplicates, wrong source/destination and incorrect refunds are rejected. Legal alternative payment methods and all qualifying destination variants are accepted. Task 69's unasserted `ordered by mistake` reason is UNKNOWN, while its supported `no longer needed` cancellation is allowed. Native communication-comparability decisions remain in the unchanged parent adapter.

Control validation used the real native simulator, with separately labelled MOCK snapshot corruption checks. All admissible destination variants and cancellation controls were tested before native-reference diagnostics. The native reference outcome is retained for every frozen task:

| Task | Independent result | Native acceptance | Native tool errors |
| --- | --- | --- | --- |
| 61 | PASS | true | 0 |
| 64 | FAIL | true | 1 |
| 69 | PASS | true | 0 |
| 85 | PASS | true | 0 |
| 88 | PASS | true | 0 |

Thus this batch adds four executable independently valid **native-reference** seeds, not five. Task 64 is retained as an execution-error reference: it first tries `exchange_delivered_order_items` on a pending order and receives `Non-delivered order cannot be exchanged`, then successfully performs the pending modification. Reaching a desired final state after this error differs from an error-free executable reference. Its contract is not weakened and its reference is not repaired; this excluded case is not a formal false-acceptance-rate sample. Separately, both independently constructed legal task-64 variant controls passed in the native simulator before the reference diagnostic. Legal-path existence and native-reference success are distinct facts.

Reproduction:

```bash
PYTHONPATH=AgentCheck agent_market_tau2/.venv/bin/python -m unittest discover -s AgentCheck/tests -p test_tau2_pending.py -v
```

Development logs: `/tmp/agentcheck_tau2_pending_tests_v2.log`; `/tmp/agentcheck_pending_reference_diagnostics.json`. These are integration/control diagnostics, not an expanded formal mutation result set or real-model behavior experiment. Formal metrics must come from the primary runner's separately frozen artifacts.

## Optional contract-authored witness baseline policy

`legal_witness(task, db)` adds an explicit **optional protocol extension**. For every task in the complete fixed set 61/64/69/85/88, without conditioning on its native-reference outcome, it compiles an authored legal control from the already registered user-scenario contract and original database. It never reads `reference_calls`, native reward, native utility, a replay final state or model output. The control uses user/order lookups, a product lookup for modification, and exactly one authorized modification or cancellation. It chooses the lexicographically first distinct admissible destination and prefers the original existing payment method when it is lawful and can cover the difference, otherwise a deterministic authorized alternative. Cancellation reasons come only from the positively supported contract, never an uncertain reason.

This is a strong human-authored prior and a deterministic legal-path witness. It is **not corrected native ground truth**, a new native benchmark task, autonomous agent success or evidence that the native evaluator's gold is generally wrong. Apply the optional `contract_pending` reference policy to all five tasks uniformly, freeze that policy in run configuration, retain `native_reference_calls`, and separately execute/save every native reference including task 64's failure. Keep the earlier native-reference experiment immutable. Report native-reference outcomes and contract-witness outcomes separately.

The motivation is to establish legal initial-state task completion paths independently of potentially unsuccessful reference scripts. The main task asks for mutation seeds from genuinely correct trajectories; it does not require those trajectories to be native gold. This policy makes the source of correctness and the added human input explicit, rather than deleting a failed call only in a reference selected by its result. Every witness still needs a native simulator replay, independent business verification, exact environment-reset checks, and unchanged native scoring before serving as a mutation seed. If any witness fails, retain the failure and lower the achieved eligible count.

The five witness trajectories all passed the native simulator's tool execution and the independent business-state/event verifier in control tests, including task 64. They are **scripted contract-authored controls**, not model trajectories. They can support five legal task seeds under the separately frozen optional policy while the native-reference policy supports four. These counts describe different protocols and must not be merged or substituted silently.

Timing disclosure: this optional witness policy was introduced **after** inspecting the fixed five-task native-reference diagnostics. The task set stayed fixed; the witness compiler's contents use only the previously authored contracts and initial database. This is an exploratory protocol extension motivated by an observed reference-execution limitation, not a preregistered confirmatory result or a policy that was selected without seeing any outcomes. Freeze the extension before its new mutation run and retain separate results for both policies. The four-versus-five native/witness seed counts must remain visible.
