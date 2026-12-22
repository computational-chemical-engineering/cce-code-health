# cce-code-health: state

Rewritten in place, about one screen. History: docs/STATE_LOG.md (append-only, grep it).
Design: docs/DESIGN.md. Decisions: docs/DECISIONS.md. Adopters: docs/adopters/*.md.

Objective: an agentic refactor loop (`codehealth` CLI + Claude Code plugin with the
refactor-loop, optimize-loop and healthy-coding skills) that raises code health without
changing behaviour and builds its own playbook; importable into any repo.
Public repo computational-chemical-engineering/cce-code-health (MIT, 0.x), main.

## Position (2026-12-22)

- Tagged v0.4.0 2026-11-18 at 6f5bc28 (plugin 0.4.0; python@1 frozen). v0.3.0 at a2c3829 (cpp@1 frozen, zones). 623 tests. Since v0.4.0 on main: brain-multiset (PR #1), bench exact wall time + even repeat (2847f98), bench `cache = "warm"` (9d30abf), --json usage check, interface private `changed` + `adapted` caller defs (34a30bf, src/cce_code_health/adapted.py), flaky timing bound dropped (ae392aa).
- Work is reactive: adopter sessions report tool issues; each fix is committed, pushed to
  main, the commit id sent back, and one line appended to docs/STATE_LOG.md.
- Adopters and where they stand:
  - OpenFlowsheet S19 (repo-wide, W4 interface lane): re-pins to cf15245 for I-12a/I-12c (text
    callers follow `from M import` moves; private names may be renamed); `[gate] no_implicit_reexport` set. 2026-11-19: its private-signature gap answered by 34a30bf (private `changed`, `adapted`); it may repin. Nothing open.
  - pymrm c1 closed locally (debt 1282.8 -> 80.0, health 5.82 -> 9.57); its push waits
    for a Desk sign-off. Its trial-config report fixed in cc00407. Lane c1-opt: numba reports fixed
    2026-11-17 (5d9f1a0 bench NUMBA_CACHE_DIR, 240294e coverage of called numba functions); it re-gates opt-O1b.
  - Peclet (v0.3.0 pinned 2026-11-17, baseline cpp@1 9619.1 / 64; gates switch to cpp@1 with its next WO): session peclet-health (TRS2) replaces
    peclet_health and plans suite-wide work; status digest sent 2026-11-17 (per-package numbers,
    cpp@0 limits, cpp@1 ideas for device code). Builds and tests on TRS2 only through it. Nine-repo cpp@1 table received 2026-11-21 (suite branch code-health-docs, docs/code_health/audit/RESCORE_2026-11-21.md; flow 4465.3/12 brain, dem 1260.7/3, voro 1329.9/19); next there: flow_bindings.cpp split by topic.
  - DSMC (new 2026-11-18, ~/Documents/DSMC, branch master): adopted 3e0cb7e, python@1, ruff/nbstripout. Nothing open.
  - agentic_science (TR09, ~/Code/agentic-science, private; new 2026-11-19): benchmarks open-weight
    models on pymrm-gallery pages; scores with scan + bench/codehealth.toml (python@1, one page,
    module_nloc share), TR09 executable. Will send (a) weak-model refactor-step trial brief and
    results (t9 recorded 114b31a, t10 weak gate recorded in seed playbook + py1 design: tuple bags,
    silent behaviour changes), then (b) arms none / short rules / rules + scan feedback. Fold findings into the playbook.
  - pymrm-gallery (new 2026-11-20, branch tooling/codehealth, worktree
    ~/Code/pymrm_suite/worktrees/gallery-codehealth; python@1, scope model.py/test_model.py/scripts/shared,
    no [gate]): SyntaxWarning note fixed 6f96b54; advised per-function `allow params -- reason`. Nothing open.
  - FoxBerry (new 2026-11-25, session foxberry on SMM-TRS2, bridge:session_015Acof2NqEG8a7jGx7G2cNj;
    multiphase CFD C++, ~/Codes/FoxBerry, upstream gitlab.tue.nl): asked pin/config for a read-only
    baseline. Answered short during the pause (v0.4.0, cpp@1, trial --config outside the tree, exclude
    third-party/generated). Onboarded on v0.4.0 cpp@1: 498 files, 88.2k NLOC, debt 5429.9, 52 brain,
    scan 7 s. `.inl` now C++ (built-in suffix, DECISIONS 2026-11-26). Nothing open.
  - pymrm c3: class-state cross-object read is a known blind spot, python@2 candidate (docs/py1/design.md section 3).

## Next action

Pause ended 2026-11-26 13:00 (hub). Reactive work. Campaign cpp@2 DONE 2026-11-28: on main (bd279ab,
170d661), no tag; Desk card cce-cpp2-start A executed; G3 missed as predicted (docs/CPP2_STATE.md).
Before any tag: Desk card for public names cpp@2, [headline], exclude_zones. param_names fix
(captures see View parameters, cpp@2 only) for peclet-health 2026-11-28. User 2026-11-28 (via suite-b8):
switch suite to cpp@2 repo by repo (peclet-health), params base weight unchanged.
Desk card cce-cpp2-numbers A VERIFIED and executed 2026-11-29: k 260 kept, C-array params counted in cpp@2
(rule array_params, ce7451e; docs 5c15fd9); peclet-health told to pin 5c15fd9. 623 tests. Open before a tag: names card.

python@1 campaign closed (docs/PY1_STATE.md is history).
Campaign cpp@1 + zones CLOSED: v0.3.0 tagged 2026-11-17 at a2c3829 (Desk card cce-v030-release VERIFIED A,
executed). cpp@1 is frozen (any change needs cpp@2). Peclet sent the v0.3.0 pin; it switches its gate
from cpp@0 (719092b) to cpp@1 when it chooses. Work is reactive again (adopter reports).
Optional, not started (advice 2026-11-18: wait for an adopter ask): gate `zones` as data for zone_ratchet/log; hide
unchanged zone rows in diff text. Rule (3) open notes closed 2026-11-18 (brain-multiset).
Scratch tools (rebuild if gone): cpp@1 trial config
/tmp/claude-1000/-home-eajfpeters-Code/f09cf2c9-1eb8-4cbc-bc24-43d3e6ca2a4f/scratchpad/c1.toml (base.toml with cpp@1);
byte-identity script /tmp/claude-1000/-home-eajfpeters-Code/4c980d79-9d8f-4423-bf32-2b51015d63c9/scratchpad/ident.sh OUTDIR
(needs PATH=.venv/bin; reference in its before/); Peclet clones
/tmp/claude-1000/-home-eajfpeters-Code/6acb3080-ac42-4dda-bdfb-676e2b649813/scratchpad/peclet (re-clone with
`gh repo clone computational-chemical-engineering/peclet-<name> -- --depth 1`; cpp@0 baseline base.toml: debt 10899.5,
brain 89); conservation /tmp/claude-1000/-home-eajfpeters-Code/54215b1c-269c-47f3-8708-9fa8bc19bd46/scratchpad/conserve.py PECLET_DIR;
capture stats /tmp/claude-1000/-home-eajfpeters-Code/04d9439e-3ffc-4be1-b736-2e124d39fd21/scratchpad/capstats.py SCANDIR PECLET_DIR.
Jobs over a few minutes (clone scans, cmp.sh): `jobrun --expect SECONDS NAME CMD...`, then `jobwait NAME` with
run_in_background (hub's jobwatch, 2026-12-05; ~/session_communicator/shared/jobwatch/README.md).
Run pytest as `.venv/bin/python -m pytest` (a PATH= prefix breaks 49 tier tests: exit 127).
Config key name `[[zones]]` (and output keys zone/zones) is final: user chose A on Desk card cce-zones-name (VERIFIED, executed).

## Open requests

- 2026-12-22 peclet-health audit: comma declarators hid captures. DONE on main as rule declarator_lists in
  the new OPEN profile cpp@3 (874 tests; cpp@2 now treated as frozen: all nine Peclet repos use it). Before
  cpp@3 freezes: marker scoring (card cce-antigaming-markers A), local-lambda charging (design.md), k recheck,
  Desk card for the freeze and its numbers. Until then the hole is open in cpp@2 repos: reviewers watch for
  packed declarations.

- 2026-12-19 anti-gaming (OFS report, user's worry): DONE on main eed1215 (added backend ignore marker
  fails diff/gate by default), a6d0297 (shape, debt flow, left-scope lines), 73465f0 ([diff] strict,
  max_relocated, config-change warning). 623 tests. OFS told. Desk card cce-antigaming-markers A VERIFIED,
  executed: default-fail stays; python@2 (complexipy no_ignore) and cpp@3 score marked code (design docs).
  Deferred: pass-through detector (python@2), --moved. Verdict docs/briefs/antigaming-verdict.md.
  OFS adopted (53e9de5f: pin 73465f0, [diff] strict = true; max_relocated unset: per-file fails CH07's planned
  moves into new files). OFS CH07 rule now: module-set cognitive total may not rise.

- python@1 campaign CLOSED: v0.4.0 tagged 6f5bc28 (Desk cce-v040-release B VERIFIED, executed).
  pymrm c2 runs on it (pinned ffc4a30, same code). S6 interface (literals_removed-only) passed, S7, S8 too;
  package debt 358.5 -> 311.3. Reports are ordinary reactive work; any scoring change needs python@2.

## Later (not started)

From the peclet-health audit 2026-12-22 (suite branch code-health-docs, docs/code_health/audit/GAMING_AUDIT_2026-12-22.md on TRS2),
as `diff` info lines: per function, the gross fall against debt re-appearing in its new helpers, split by
metric (a whole-scope/touched ratio is 1.000 by construction); per new struct, the number of distinct
functions taking it (one builder + one reader = parameter packing).

Module-set-aware `[diff] max_relocated` (OFS 2026-12-19: debt rising outside a named file set / the set's
fall, so planned moves into new files inside the set pass). CodeScene calibration (user: later); benchmark tiers that skip or relax when the step's
changed code is not run by the workload (pymrm c1: bench false rejections under load); restructure-mode warning for tests that patch a moved
name; docs-sync review lane, exemplars, C++ D1/D2 and public-header
rules; restructure with build-file edits; the flaky
tests/test_interface.py::test_exact_plan_passes_and_logs_interface (seen once, "HEAD's tree
differs from the tree the gate judged"); possibly a python@1 profile for complexipy 9.

## Key anchors

- Gate: src/cce_code_health/gate.py (`gate`, `_benchmark`, `_fill`, `literal_drops`).
- Interface rules: src/cce_code_health/interface.py (`public_api_problems`,
  `old_path_importers`, `_callers`).
- Clone detection: src/cce_code_health/duplication.py. Config keys: config.py.
- Backend pins: pyproject.toml (complexipy==8.3.0 for python@0, lizard==1.26.0 for cpp@0).
