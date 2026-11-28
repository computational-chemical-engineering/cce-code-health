# Brief: cpp@2 design pass (think)

Do not spawn sub-agents yourself. Do not edit src/ or tests/. Write one file: docs/cpp2/design.md
(at most about 100 lines), and reply with a summary of at most 30 lines.

## Task

Turn the proposal in docs/briefs/cpp2-proposal.md into an exact, implementable spec for a new
profile cpp@2 (plus any config and report keys it needs), and add gates with numbers to the gate
table in docs/CPP2_STATE.md (append rows below the existing ones; never change existing rows).
Each decision: the choice, the rejected alternative, one or two lines of reason.

## Questions to decide

1. Headline score. Today `totals()` (src/cce_code_health/cli.py `totals`) gives `health` as the
   NLOC-weighted mean of per-file display scores (src/cce_code_health/report.py `file_report`,
   `_DISPLAY_PENALTY`), across all languages in a mixed repo (Peclet configs are python@0+cpp@1).
   Define the cpp@2 headline: formula (density-based, e.g. 10*exp(-d/k)), denominator (file
   NLOC or function NLOC; zone rows in zones.py use fn_nloc for device code, which has no files),
   whether file smells (large_file, duplication) enter it (they make it split-variant), how it
   combines with a Python part of the same repo, and the constant k with a calibration rule you
   can state before seeing the result. Key names in scan/diff JSON and text. The per-file display
   score stays as a hotspot hint.
2. Params charge: soft knee (weight 1 up to excess 5, then 0.25) vs a hard cap at 5. Default in
   the state file: soft knee, because a cap makes a launcher's parameter growth beyond the cap
   invisible to the debt ratchet. Confirm or overturn; give the exact profile field and formula
   (general per-metric knee, or params only).
3. Headline zones (proposal 3): a config key that leaves chosen zones out of the headline while
   their rows, debt and the gate stay. Name and place it (top level, or inside [[zones]]; the key
   name `[[zones]]` is final, docs/DECISIONS.md). Config key names are hard to change later.
4. Frozen-profile safety: how cpp@0, cpp@1, python@0 and python@1 output stays byte-identical
   (new keys only when a cpp@2 profile is active?). Gate G0 checks it on nine repos.
5. Anything else that belongs in cpp@2 now rather than later, or that the proposal gets wrong.
   Be brief; unasked additions need a strong reason.

## Facts already established

- cpp@1 is frozen (v0.3.0). A profile changes only by a new one (src/cce_code_health/profiles.py
  docstring). Debt per function = sum_m w_m * max(0, value_m - threshold_m) (report.py
  `function_debt`); cpp thresholds ccn 10, nloc 70, nesting 3, params 5, captures 12; weights
  1, 0.1, 3, 1, 0.5.
- The gate and `diff` judge debt over touched files and new brain functions, never `health`.
- References, scan JSONs and tools: docs/CPP2_STATE.md (table of nine repos; dem campaign
  548c66b -> e1aed81: debt 1664.0 -> 1260.7, cpp@1 health 6.31 -> 6.38). Clones with full history
  and base scans are in the scratch directory named there; cpp2/shares.py and cpp2/scanall.sh
  show how to read them. You may run read-only computations on them (prototype the formulas in
  a scratch script, not in src).
- Zones: README "Usage (0.2)" [[zones]] paragraph; src/cce_code_health/zones.py; design notes
  docs/CPP1_LAYERS.md section "Zones". Peclet's zones: user, host, device (`KOKKOS_LAMBDA` marker).
- Rejected in the proposal itself: per-zone profiles (debts in different units cannot be summed),
  excluding examples/.
- python@1 lesson (agentic_science t10, seed playbook "Tuple bag"): a parameter-count target is
  gamed by packing; in C++ the honest fix is a value struct of Views (one concept).

## Output

docs/cpp2/design.md: one section per question with the decision, then "Spec" (profile fields,
formulas, config keys, JSON/text keys, exact numbers), then the gate rows you appended, with the
prototype numbers that justify each threshold.
