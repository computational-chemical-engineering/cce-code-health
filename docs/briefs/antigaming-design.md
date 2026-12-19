# Brief: anti-gaming countermeasures for `codehealth diff` (design triage)

For: think (Opus, xhigh). Advice only: no edits to src/ or tests/. Do not spawn sub-agents yourself.

## Question

OpenFlowsheet-TR09 (adopter, ~/Code/OpenFlowsheet) reports, on behalf of the user, that debt
can fall through cosmetic refactors, and proposes six countermeasures. Decide for each: adopt
(and in which form), defer (python@2/cpp@3 or later), or reject, with the reason. Then give one
ordered implementation plan for what is adopted, small enough for one or two commits each.

## The report (verbatim numbers)

OpenFlowsheet, one config (scope src/openflowsheet/*): v0.4.0 debt 6893 (70.5 per kNLOC, 50
brain), v0.5.0 1878 (17.4, 0; campaign S17/S19), v0.6.0 2156, main 4440 (33.1, 15). The S19
drop came while NLOC grew about 10 %. Nothing tells a reviewer whether an extraction made the
code easier to understand or only moved complexity under the per-function thresholds. Its
campaign CH07 (5-module paydown) wants a gate that resists cosmetic wins.

1. Threshold cliffs: debt is excess over per-function thresholds, so splitting a 120-line
   function into three 45-line ones scores large progress. Report a conserved quantity beside
   debt (sum of CCN, or no-threshold cognitive total) and the ratio in `diff`; optionally flag
   new functions within 10 % under a threshold.
2. Pass-through extraction: flag new private functions with one call site that forward most
   parameters unchanged or take and return the same state tuple/object; an "extraction quality"
   line (count and share) in `diff`.
3. Displacement: `diff` reports debt over touched files; add the whole-scope total before and
   after, warn when touched-file debt falls much more than the scope total.
4. Coupling into hiding: report fan-out and max call-chain depth changes for touched modules.
5. Suppressions and config: make `diff` (not only `gate`) fail on any change to scope,
   include/exclude or thresholds, and on any added ignore or suppression marker.
6. `diff --moved`: function-level moved-code view separating moved code from new glue.

OpenFlowsheet meanwhile (its DECISION LINE07-CH07-TOTAL): whole-tree total must fall by at
least 80 % of the module set's fall; diff leaves .codehealth/ untouched and adds no ignore
markers; reviewer checks helpers for pass-through, long parameter lists, shared mutable state.

## What the tool already has (check, do not re-derive)

- `diff` (src/cce_code_health/cli.py:192 `cmd_diff`): base config (`config.load(repo, base)`,
  "a change cannot loosen it"); debt over touched files must not rise; new brain functions,
  new file smells, class-state rises (python@1 rule `state`, classstate.py) fail; new
  suppressions are listed as rows (not failures); zones, architecture rules (layers, forbid,
  import cycles: architecture.py), docs checks.
- `gate` (gate.py): for a function target, `target_debt`, `new_in_file` (new functions with
  debt) and `relocated` = their debt / the target's drop (README.md about line 412-419; Peclet
  dem S3 relocated 0.99 and 0.95). Loop may not edit config, suppressions or tests
  (docs/DESIGN.md:154).
- python@1 (docs/py1/design.md): cognitive threshold 9, params 4, bumps, boolops, state_writes
  (class channels: a helper pair communicating via new self fields raises S and fails), clones
  (rule clones, duplication.py/pyclones.py). Known blind spots in py1/design.md section 3
  (cross-object field reads; module-level code).
- C++ cpp@1/cpp@2: kernel split conserves the file's sum of CCN - 1 (cpp_backend `_split`); cpp@2
  has a density headline debt/kNLOC (zones.py) chosen to be split-invariant (docs/cpp2/design.md).
- Run log + `stats`: relocated share per recipe.

## Constraints (standing, not yours to change)

- Existing profiles python@0, python@1, cpp@0, cpp@1, cpp@2 keep their numerics: scan JSON and
  stdout and `config --check` output byte-identical. A new scoring is a new profile version.
  New `diff`/`gate` report lines and new opt-in failures are allowed if default behaviour of an
  existing config stays the same, or the change is argued (a default-on failure breaks adopters'
  CI on upgrade).
- Python backend: complexipy 8.3.0 (cognitive per function), C++: lizard 1.26.0. A conserved
  total must be computable from what the backends already give (or argue a cheap addition).
- No em dashes in any text.

## Output wanted (about 60 lines, to docs/briefs/antigaming-verdict.md)

Per item 1-6: verdict (adopt now / adopt opt-in / defer / reject), the exact form (JSON key,
text line, failure or info, config key if opt-in, default), the gaming it closes and the one it
does not, cost estimate in lines. Then: the conserved quantity you pick for item 1 and why
(sum CCN vs cognitive total vs other; behaviour under a pure split, an inline, a move), with a
three-line numerical example. Then the ordered plan. Then open questions for the user (only
real value judgments).
