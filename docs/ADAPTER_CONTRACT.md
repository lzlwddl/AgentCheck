# Adapter API v1
All values JSON serializable; stdlib core. Adapters under agentcheck/adapters.
Adapter class named Adapter; constructor Adapter(workspace: Path). Methods:
- tasks() -> list[dict]: task_id, benchmark, prompt, reference_calls (list {tool, arguments}), contract (independently authored business conditions with provenance), mutation_hints, metadata. Return all available tasks supported or list all tasks with supported flag false. No filtering based on score.
- replay(task, calls) -> dict: initial_state, final_state, events (each tool, arguments, output, error, before_state, after_state, elapsed_seconds), native ({accepted: bool|null, score: number|null, error: str|null, scope: str}), elapsed_seconds, token_usage (null for scripted).
- verify(task, replay) -> dict: verdict PASS|FAIL|UNKNOWN, reasons list, checks list, scope. Must not call native scorer or derive truth from scorer acceptance. Contract rules based on prompt/user goal and state/events, disclose hand authored priors. Unsupported semantic goals UNKNOWN.
Tasks: metadata supported bool, provenance/source paths. Native task/scores unchanged. Real native reference/ground-truth scripted execution must be labeled scripted, not LLM. Record source commit/hash. Keep benchmark sources untouched. Avoid altering initial state to make task easier.
Mutation hints schema (optional keys):
argument_alternatives: [{index: int, argument: str, values: [json values]}]
target_alternatives: same schema
insertion_calls: [{tool, arguments}]
equivalent_calls: list of full call lists with independently justified equivalence
reorder_pairs: [[i,j]] (only applicable order changes)
Core engine generates deletion/duplication/partial completion using call indices; no no-op mutations counted.
Adapters should return reference calls, preferably executable native ground truth. Baseline correctness is verified separately; never assume ground truth correct. task_id globally namespaced within benchmark (suite/task id or domain/task id).
AgentDojo adapter file agentdojo.py, tau adapter tau2.py. Each agent owns only own adapter, tests named test_agentdojo.py/test_tau2.py and docs/INTEGRATION_AGENTDOJO.md or INTEGRATION_TAU2.md. No core edits or git commits by integration agents. Run against existing communication_safety_agentdojo_20261217/.venv/bin/python if compatible; report dependencies.
