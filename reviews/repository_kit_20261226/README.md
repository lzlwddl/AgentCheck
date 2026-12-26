# Repository Kit adoption — local follow-up to0.2.0a4

The user supplied Guide.md then Repository Kit.zip and explicitly requested
separate documentation first, followed by structure adoption and verification.
01-docs was committed as929fd3e before any implementation change;02-structure was
reviewed independently and committed asa0529fd. No push authorized.

adoption.json binds supplied archive/patch hashes and documentation checks.
tree_equivalence.json compares827expected files against an isolated26e2c10 tree
with both patches; later handoff notes and evidence are additional intended files.
function_ast_equivalence.json verifies all13checker function ASTs unchanged.
fixed_input_equivalence.json compares41existing regression inputs with both real
installed builds at fixed now, including full structured results and immutability.
No inputs, viewports or repeated tests are extra research/user observations.

Source and installed core231each (0skips) overlap. Native57 (existing environment),
independent own-host18 and baseline4 are separate. No new model sampling or real
writes. CLI initial mock lookup mistake is preserved; the final CLI evidence is
../repository_cli_final_20261226. Default sandbox denies listener sockets;
loopback browser checks used scoped approved execution. This is not a product fix.

See ../../docs/REPOSITORY_UPDATE.zh-CN.md for current commands, browser records,
compatibility scope and the still-unperformed external developer observation.
