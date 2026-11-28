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
Gates the design pass adds are appended below, before their runs.

## Position

2026-11-28: brief accepted (reply to suite-21). Clones and cpp@1 references done. Next: think
design pass (brief docs/briefs/cpp2-design.md), then implementation in the cpp2 worktree.

## Open decisions (defaults)

- params knee vs cap: default soft knee (a cap blinds the ratchet beyond it).
- headline score constant k: think proposes with a calibration rule.
