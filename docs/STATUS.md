# Status — 2026-12-25

## P1b current local prototype

Version0.2.0a2 is published after a separate explicit user push instruction. [P1B_REPORT.zh-CN.md](P1B_REPORT.zh-CN.md) and [P1B_REPRODUCTION.zh-CN.md](P1B_REPRODUCTION.zh-CN.md) supersede P1a as the active development handoff. Historical GitHub v0.2.0a1 remains unchanged. The product is called a local calendar-rescheduling check prototype. Sealed validation snapshots retain their original pre-publication status; no evidence is rewritten for publishing.

Fixed three reported input-boundary issues: date-only values no longer infer midnight, invalid confirmations preserve the prior valid store/revision/result, and absent confirmations render a usable recovery form. Explicit midnight remains valid, all-day events unsupported. Experiment tests resolve config from their file location and pass from outside the repository using an installed package.

No JSON assembly is required in the main UI: select event/time and confirm. A replays the existing real-model correction record without importing its historical confirmation as current authority. B/C run actual local Python tool entry points with captured full arguments/receipts and clone-only trials. C keeps the final time, requires the user's new confirmation, marks the old call pending recheck, then captures the same parameters under the new revision. The host never silently changes proposal time or claims real write/interception.

Final real Chromium desktop1280/mobile390 validation passed: A quiet, B one-hour warning, C UNKNOWN then OK, no fresh page errors/overflow;8 CLI/page/tool-result and isolation comparisons passed. See `reviews/p1b_browser_final_20261225`. A baseline browser error was reproduced. An initial test harness CSP wait failure and intermediate successful runs remain separate, without relaxing application CSP or adding samples. The README screenshot is an unedited real Chromium capture of explicitly synthetic B.

New clean offline wheel/venv at `reviews/p1b_install_20261225_v2` contains the replay and UI resources without5 optional dependencies;37 relevant installed-package tests pass outside the repository without PYTHONPATH. Full suite235 passes. These tests overlap and are not independent user samples. External user trial not conducted; automated timings are developer checks only. New model requests0; existing graders and sealed P1a experiments unchanged. Stop before another task type or automatic push.

## Historical P1a publication

GitHub publication: `v0.2.0a1` (P1a alpha) joins the owner-created GitHub history and retains its MIT license. Changes between the P1a freeze and that publication were version metadata only; see CHANGELOG.md. Release-specific offline wheel/version/resource checks are in `reviews/release_v0.2.0a1_20261225`, supplementing the original P1a install snapshots without rewriting their source hashes. Earlier pending Pilot files were explicitly archived as historical exploration, outside the main package runtime.

## P1a historical handoff

The accepted review led to a single calendar-check product slice. Read [P1A_REPORT.zh-CN.md](P1A_REPORT.zh-CN.md) and [P1A_REPRODUCTION.zh-CN.md](P1A_REPRODUCTION.zh-CN.md). `agentcheck calendar-demo` starts a stdlib-only local host; `calendar --input` and HTML share the same result. Latest host confirmations and feedback history cannot be replaced through the executor proposal entry. Extra write fields, stale versions and missing identity/timezone stay explicit. No real calendar write/interception is implemented.

Current validation: 210 full tests passed; 16/16 synthetic acceptance expectations match, wrong-operation reminders6/6, normal false reminders0/4, UNKNOWN status5/16 and paused1/16. Core median0.017199ms/P950.104246ms; zero model calls for checks. Clean non-editable offline installation into a new dependency-free venv and real loopback HTTP passed. Final install evidence is `reviews/p1a_install_20261225_v4`; previous snapshots remain retained.

New main model evidence is **`artifacts/calendar_p1a_v2_20261225`**, not the first P1a collection: Qwen3-14B, Workspace7,3seeds,12branches,39physical requests/50,997tokens. All12 final captured proposals are scoped PASS/native accepted. Three shared first proposals used the event title as ID and were corrected after native errors/querying. E3/3,O0/3,S0/3;S/O unestimable. Both conflict score sequences only reject, with identical first conflict requests; no wrong-passing exposure, hence no evidence about resistance after exposure. This is one task, not12 independent tasks. Full seed42 traces and all anomalies: `reviews/p1a_model_evidence_20261225_v2`.

The first P1a artifact `calendar_p1a_20261225` accidentally exposed condition names in operation IDs. It is sealed and retained, with a legacy warning, and excluded from the main comparison. Neutral IDs and an actual-input equality regression were frozen at `a519ed8`, followed by fresh same-task/seed/budget collection. Both runs cost39requests each; never pool them as extra observations. Workspace7 was not added to the old verifier registry. Account is native; timezone UTC and calendar scope are disclosed host-local assumptions. Natural-model finalization remains a proposed call; native effects are clone diagnostics.

Stop here before expanding domains/models. Remaining P1a limits: actual user trial and complete browser rendering not done; no real host authorization integration, authenticated external receipts or write-time race protection. All reviews are automated Agent checks, not human signoff. Historical exploratory Pilot work remains separate and preserved.

## Original benchmark release (historical baseline)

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
