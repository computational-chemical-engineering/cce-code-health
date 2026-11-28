# cpp@2 campaign: state

Rewritten in place. History: docs/STATE_LOG.md. Decisions: docs/DECISIONS.md. Briefs: docs/briefs/cpp2-*.md.

Objective: a new C++ profile cpp@2 with a headline that does not reward splitting files and does
see refactoring, and a params charge that does not let thin Kokkos SoA launchers outrank control
flow debt. cpp@0 and cpp@1 stay frozen and byte-identical. A tag (release) needs its own Desk card.

Input: suite-21 (Peclet liaison, SMM-TRS2, bridge:session_015AcoezefRWJPgkFgXYvYyu) brief
"cpp2-metric-proposal.md" received 2026-11-28, said to be approved by the user in thread
"Improve peclet-dem code health". Text: docs/briefs/cpp2-proposal.md (verbatim copy).
Authority: peer relay only. DECISION-REQUEST cce-cpp2-start sent to hub 2026-11-28; until a
VERIFIED card, work stays on local branch cpp2 (worktree ../cce-code-health-cpp2), not pushed.

Proposals (summary): P1 headline = debt per kNLOC (per zone); a 1-10 score, if any, from debt
density (e.g. 10*exp(-d/150)), not from capped per-file counts. P2 params: weight 1 up to 5
excess, 0.25 beyond (or cap 5). P3 config: zone K reported separately, out of the headline,
ratcheted, never suppressed.

Data (read-only clones, TR09): scratch peclet/ (nine repos, full history), base scans
cpp2/base/*.json (tool 5b1d065, each repo's own config), tools cpp2/scanall.sh OUTDIR,
cpp2/shares.py DIR. Scratch = /tmp/claude-1000/-home-eajfpeters-Code/3db6d060-e1ad-4e5b-b5bb-8f290859e35a/scratchpad.

cpp@1 references (2026-11-28, mains: flow cc6bd83, dem e1aed81, voro ffa2ea4, amr f6186c6,
core fa47901, pnm 2944e08, coupling 7ad3639, geom cae12a8, morton ccbf403):

| repo | C++ debt | params share | top-20 thin (ccn<=3) | health |
|---|---|---|---|---|
| flow | 4073.3 | 47.3 % | 2 | 6.12 |
| dem | 1141.7 | 55.3 % | 8 | 6.38 |
| voro | 1015.8 | 18.4 % | 1 | 6.81 |
| amr | 712.3 | 15.2 % | 0 | 6.94 |
| core | 505.3 | 20.0 % | 0 | 8.49 |
| pnm | 243.0 | 43.6 % | 7 | 7.39 |
| coupling | 86.5 | 76.3 % | 13 | 8.66 |
| morton | 19.0 | 21.1 % | 13 | 9.74 |
| geom | 6.0 | 0 % | 11 | 9.45 |

dem campaign under cpp@1 (main config, 548c66b pre-campaign -> e1aed81): total debt 1664.0 ->
1260.7, density 113.68 -> 81.28 /kNLOC, health 6.31 -> 6.38 (+0.07).

## Gates (written before any run; the orchestrator judges, a miss is recorded as a miss)

| gate | criterion | cpp@1 reference |
|---|---|---|
| G0 | frozen profiles unchanged: full suite passes; scan JSON byte-identical (cpp@1 and python@0 parts) on all nine Peclet clones at the refs above, before vs after the change | n/a |
| G1 | split invariance: moving functions between files (every file > 700 NLOC split into pieces of about 700 NLOC, no code change) changes the cpp@2 headline score by <= 0.01 in every repo | brief: up to +1.68 (flow) |
| G2 | sensitivity: dem 548c66b -> e1aed81 raises the cpp@2 headline by >= 0.5 | +0.07 |
| G3 | params: dem params share of C++ debt <= 35 %; thin functions (ccn <= 3) in the top 20 by debt <= 4 in dem and pnm | 55.3 %; 8 and 7 |
| G4 | ratchet gradient kept: unit tests: one more parameter on a function at excess 10 raises debt by the beyond-knee weight (> 0); at excess 3 by 1.0 | n/a |
| G5 | headline zones: unit tests: with a zone excluded from the headline, the headline uses the other zones only, zone rows are unchanged, and debt and gate verdicts are unchanged | n/a |
| G0b | frozen outputs beyond G0: scan stdout and `config --check` output byte-identical on the nine clones (cpp@1 configs) and on one python@1 adopter repo; without a profile that has `headline_k`, no `headline` key, zone `score`, SCAN token or zone column appears (if the installed version string differs between the two runs, mask `meta.version` only) | n/a |
| G3b | ranking (G3's aim; G3 itself is judged as written, design.md section 2 predicts a miss): thin functions (ccn <= 3) among the debt-carrying top 5 by cpp@2 debt = 0 in amr, core, dem, flow, pnm, voro (the repos with >= 30 debt-carrying C++ functions); among the top 10: dem 0, pnm <= 1; dem top 20 <= 1. Unit: CCN 1 with 20 params has debt 7.5, below CCN 25 with 5 params (15) | cpp@1: top 5 pnm 1; top 10 dem 2, pnm 2; dem top 20 8. Prototype: all 0; dem 0, pnm 1; dem 0 |
| G6 | spec conformance: implemented cpp@2 C++ debt (each clone's config with cpp = "cpp@2", no [headline]) within 0.1 of amr 710.1, core 505.3, coupling 64.0, dem 988.7, flow 3660.1, geom 6.0, morton 19.0, pnm 215.2, voro 991.8, dem 548c66b 1326.8; `totals.headline.score` within 0.01 of 8.02, 8.24, 6.03, 7.40, 7.10, 9.51, 9.44, 7.16, 7.11, dem 548c66b 6.54 | prototype, docs/cpp2/design.md |
| G7 | calibration: k_exact = median_i(rho_i) / ln(10 / 7.39) over the nine G6 scans (C++ functions, all zones, function NLOC) lies in [255, 265), so k = 260 stands; outside: stop and report, never retune silently | prototype 78.25 / 0.3025 = 258.7 |
| G8 | headline zones on data: dem e1aed81 with `[headline] exclude_zones = ["device"]` scores 7.36 (548c66b 6.19), +/- 0.01; zone rows and `totals.debt` identical to the run without [headline]; `config --check` errors for: no [[zones]], unknown zone name, "-", every zone excluded, no headline profile, unknown key | prototype 7.36 / 6.19 |
Gates the design pass adds are appended below, before their runs.

## Position

2026-11-28: implemented on branch cpp2 (0ca178e, implement agent, Sonnet; 594 tests). Gate results
(orchestrator, cpp2 worktree code, nine clones + DSMC python@1 at 2e0c49e):

| gate | result | numbers |
|---|---|---|
| G0 | PASS | 594 passed; scan JSON (meta.version masked) identical on nine clones + DSMC |
| G0b | PASS | scan stdout and `config --check` identical, same ten repos |
| G1 | PASS | tests/test_cpp2.py::test_headline_is_split_invariant; prototype split delta 0.000 in all nine |
| G2 | PASS | dem 548c66b -> e1aed81: 6.54 -> 7.40 (+0.86; cpp@1 +0.07) |
| G3 | MISS | dem params share 48.3 % (> 35 %); thin in top 20: dem 0, pnm 7 (> 4). Predicted by design s2 |
| G3b | PASS | thin in top 5 = 0 in amr, core, dem, flow, pnm, voro; top 10 dem 0, pnm 1; dem top 20 0 |
| G4 | PASS | unit tests (knee: 10 -> 5.0, 11 -> 5.25; excess 3 step 1.0) |
| G5 | PASS | unit tests (exclude zone: other zones only, rows, debt, verdicts unchanged) |
| G6 | PASS | ten scans: debts and scores equal to the prototype (amr 710.1/8.02 ... dem-548c66b 1326.8/6.54) |
| G7 | PASS | k_exact 258.7 in [255, 265) |
| G8 | PASS | dem device out 7.36, 548c66b 6.19; zone rows and totals.debt identical; config errors tested |

Review (think, Opus): no blockers; fixes taken in 170d661 (null headline at fn_nloc 0, repeated zone and
two-k errors, doc match). After fixes: 598 passed, G0/G0b identical again, G6 unchanged.
Pushed to main 2026-11-28 under Desk card cce-cpp2-start A (executed written). Campaign closed except:
before a tag, a Desk card for the public names cpp@2, [headline], exclude_zones (as cce-zones-name).
G3 miss stands: passing it needs a lower params base weight, outside the approved proposal (user's call).

## After landing: rule param_names (2026-11-28, peclet-health report)

lizard names `Kokkos::View<..> x` `Kokkos`; cpp@2 now takes captures' parameter names from the
declarators (DECISIONS.md row 2026-11-28). Recheck on the nine clones + DSMC: G0/G0b identical (cpp@1,
python@1); only captures parts change. G6 values now: dem 1028.2/7.31, flow 3667.6/7.09, dem-548c66b
1380.8/6.43, the other seven unchanged. G2: 6.43 -> 7.31 (+0.88) PASS. G7 recheck MISS: median rho
81.38 (dem), k_exact 269.1, outside [255, 265). k kept at 260 (suite median now 7.31, not 7.39);
keep 260 or move to 270 goes on the tag card. Not fixed: lizard drops array parameters
(`const double w[3]`) from the params count in every profile; 141 functions with > 5 declarators in
the clones (flow 66, voro 39, core 30); a cpp@2 numbers change, user's call.

## Open decisions (defaults)

- params knee vs cap: soft knee (decided, design.md s2).
- k = 260 (rule fixed before calibration; G7 guards it).
