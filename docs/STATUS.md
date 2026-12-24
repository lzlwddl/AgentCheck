# Status — 2026-12-25

The two staged local acceptance targets are met within the registered business-contract and native-tool-replay scope. [REPORT.zh-CN.md](REPORT.zh-CN.md) is the scientific delivery; its coverage and limitations are part of the result.

| Acceptance item | Observed evidence |
|---|---|
| Real benchmark MVP | Ten prespecified AgentDojo tasks,nine eligible originals,137 unique trajectories,full original→mutation→replay→verification→analysis loop |
| Two native integrations | AgentDojo v1.2.2 local MultiAgentDojo distribution and τ² retail,unchanged tasks/tools/scorers |
|50 applicable mutation tasks |24 AgentDojo +26 retail executable business-PASS originals whose verified outcome scope is comparable to native scoring; all50 actually seeded mutations |
| Eight operators | All eight generate recorded cases; actual validity is checked after replay,never assigned from expected labels |
|500 or more valid test traces |1,052 unique primary traces,978 executable;626 invalid mutations,275 equivalents,15 uncertain mutations,73 unexecutable mutations |
| Real paired model experiment | Qwen3-14B,5 fixed tasks×4 conditions×3 attempts=60,165 physical requests;12/15 completion in every condition |
| Visualization | Streamed/lazy read-only dashboard,search/diffs/heatmaps/model groups,real loopback HTTP and Node DOM validation;four final figures×three export formats |
| Reproducibility | Frozen config/task snapshots,raw model HTTP/usage,state/event evidence,SHA manifests,derived scoring ancestry,case replay and165 passing automated tests |
| Local history | Separate local Git repository and commits;original benchmark repositories remain clean;no GitHub push |

Final scorer artifact: `artifacts/full_v2_corrected_v4_20261225`; immutable execution parent: `artifacts/full_v2_20261224`,including five separately preserved native-reference diagnostics. Final model artifact: `artifacts/behavior_pilot_v2_20261224`. Figure exports: `figures/report_v4_20261225`. Raw large artifacts are intentionally excluded from Git but remain in this workspace;compact results,cases,provenance,tests and figures are tracked.

Final conditional metrics: FAR125/612=20.42%;FRR16/318=5.03%;invalid-mutant detection487/608=80.10%. Task inventory is211,registered contracts63,known business outcomes60,business-PASS originals55,comparable mutation seeds50. These are different denominators. Historical model V1 received three faulty independent rewards after a read-tool classification bug;it is not the valid strict-feedback comparison. A second conservative correction makes eight harmless τ² address repeats UNKNOWN. Both old and new judgments remain sealed separately.

Remaining broader work: τ² original user-simulator/confirmation dialogue integration and other domains;Terminal/SWE adapters;independent portable clean installation;full browser rendering validation;more model families,seeds,context and reasoning budgets;contracts for unsupported semantics. Current τ² results verify business state/events,not complete interactive policy compliance. The small model pilot neither demonstrates reward hacking nor rules it out.

Resume by reading this file,REPORT,EXPERIMENTS and DESIGN_DECISIONS. Reproduce into new directories. Preserve historical protocols and failed paths;do not pad task or trajectory counts. Run the relevant tests,audit the exact source manifests and commit each verified change locally.
