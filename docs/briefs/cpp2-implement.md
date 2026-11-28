# Brief: implement profile cpp@2 (implement agent)

Do not spawn sub-agents yourself. Work only in the worktree /home/eajfpeters/Code/cce-code-health-cpp2
(branch cpp2). Use its own venv: `.venv/bin/python`, `.venv/bin/codehealth`. Never push, never touch
/home/eajfpeters/Code/cce-code-health (main checkout) or the clones under the scratch directory.

## Task

Implement section "Spec" of docs/cpp2/design.md exactly, plus tests and docs. The spec is complete:
profile fields `knees` and `headline_k`, PROFILES["cpp@2"], the knee branch in report.py
`function_debt`, `totals.headline` (cli.py `totals` and `group_totals`), zone `score`
(zones.py zone totals), the SCAN text token and zone `score` column, and the `[headline]` config
table with its errors and `config --check` info line (config.py). Sections 1-5 of design.md give
the reasons; follow the Spec where the two seem to differ and report it.

Hard rule (frozen profiles): with cpp@0, cpp@1, python@0 or python@1, every output (scan/diff/gate
JSON and text, `config --check`) must stay byte-identical. New keys, tokens and columns appear only
when a profile with `headline_k` is active; `function_debt` keeps its present expression for any
metric not in `p.knees`. Do not reorder or reformat existing output.

## Tests to add (tests/test_cpp2.py; reuse helpers from tests/test_cpp.py and tests/test_git.py)

- Knee: params 5 -> 0; 8 -> 3.0; 10 -> 5.0; 11 -> 5.25; 20 -> 7.5 under cpp@2; under cpp@1 the
  same functions give 0, 3, 5, 6, 15 (G4: one more parameter at excess 10 adds 0.25; at excess 3
  adds 1.0). A CCN-1 function with 20 params (7.5) has less debt than a CCN-25 function with 5
  params (15.0) (G3b unit).
- Headline: score = round(10*exp(-1000*D/N/260), 2) over C++ functions only (a mixed repo's Python
  functions excluded), N = function NLOC; identical score when the same functions are split over
  two files (G1 unit); `totals.headline` absent under cpp@1 (and no SCAN token, no zone column).
- `[headline] exclude_zones = ["device"]` (G5, G8): headline over the other zones only; zone rows,
  totals.debt and the diff/gate verdicts unchanged vs no [headline]; an excluded zone keeps its own
  `score`. `config --check` errors: no [[zones]], unknown zone name, "-", every zone excluded, no
  headline profile active, unknown key, wrong type.

## Docs

README: a "Profile cpp@2" paragraph in the C++ section (what changes vs cpp@1, the formula and k,
`[headline]`, that the headline is display only and never gated, that switching profiles needs a
new ratchet baseline). profiles.py module docstring: one line for cpp@2.

## Acceptance (run all, report each result)

1. `.venv/bin/python -m pytest -q > LOG 2>&1; tail -1 LOG`: all pass (572 before your change, plus
   yours). LOG under the scratch directory
   /tmp/claude-1000/-home-eajfpeters-Code/3db6d060-e1ad-4e5b-b5bb-8f290859e35a/scratchpad/cpp2/.
2. G6: `$SCRATCH/cpp2/g6.sh $SCRATCH/cpp2/g6` prints one line per repo. Each C++ debt within 0.1 and
   each score within 0.01 of: amr 710.1/8.02, core 505.3/8.24, coupling 64.0/6.03, dem 988.7/7.40,
   flow 3660.1/7.10, geom 6.0/9.51, morton 19.0/9.44, pnm 215.2/7.16, voro 991.8/7.11,
   dem-548c66b 1326.8/6.54. Paste the ten lines in your report. A mismatch: find the cause in your
   code; do not change the expected numbers or the formula constants.
3. Commit on branch cpp2, staging named paths only (never `git add -A`), message
   "Profile cpp@2: params knee and density headline" with these trailer lines:
   Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
   Claude-Session: https://claude.ai/code/session_015AcoezXz5dwiVjCQRxqDJD

The orchestrator runs the byte-identity gates (G0, G0b) itself; you need not.

## Report (at most 30 lines)

Files changed, the test count, the ten G6 lines, the commit id, and anything in the Spec you found
ambiguous or had to decide.
