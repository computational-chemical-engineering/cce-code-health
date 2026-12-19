# Verdict: anti-gaming countermeasures for `codehealth diff`

think (Opus 5.5), 2026-12-19, advice only. Answers docs/briefs/antigaming-design.md, using the
orchestrator's OFS cases R (ddb2e96a, executor.py) and S (f8cd422e, mass.py).

## Headline
- **A live hole that the report missed:** each backend drops a function that carries its own ignore comment, and codehealth
  then scores that function 0. Measured on main: a python@1 function with cognitive 60 reads cognitive 0 after
  `# noqa: complexipy` (complexipy 8.3.0 also takes `# complexipy: ignore`, any case or spacing).
  lizard 1.26.0 drops a function on `#lizard forgive`, `forgives` or `forgive(ccn)`, written inside
  it or just before it. python_backend.py:260 turns "absent" into 0. cpp_backend.py has no forgive handling. diff lists only
  codehealth's own `allow` comments (cli.py:222), so the drop counts as progress. OFS src carries no marker today.
- No cosmetic commit exists to calibrate a detector (OFS: 0 true positives in about 400 S19 commits).
  So item 1 becomes a review aid that shows the decomposition. It never fails a diff.

## Per item
1. **Threshold cliffs: ADOPT NOW, info.** Row `  shape (touched): functions 13 -> 16, cognitive 83 -> 83,
   params p0 -> p1, function nloc 238 -> 258` (C++: `decisions` = sum(ccn - 1)). JSON `shape: {base, head}`
   per language, computed from the records analyze_ref already returns. It closes this case: a split shows debt down while complexity stays flat
   (S: debt 33.0 -> 8.0, cognitive 83 -> 83, params +10, NLOC +20). R shows its real gain where it lies
   (cognitive 130 -> 130, params down, function NLOC -107). It does not judge which split is good. A single ratio
   would flag R as well, so the row carries no ratio and no failure. Near-threshold flag: DEFER. With integer thresholds 9 and 4, the
   10 % band means "equal to the threshold". It is uncalibrated. Do it later as a campaign histogram in `stats`. Cost about 25 + 30 test lines.
2. **Pass-through: DEFER (python@2 candidate).** The >= 7-param forward rule gave only false positives on OFS.
   Only the state-threading form `a, b, c = _f(a, b, c)` deserves a labelled corpus (>= 3 names, the same set
   in and out, a private function, one call site). It would not catch state bundled into a mutable record, which was R's move. That move was legitimate in R,
   and it is the py1 blind spot in design.md section 3. Cost if built: about 80 + 60 lines.
3. **Displacement: REJECT as stated.** Under the base config, the whole-scope delta is identical to the touched-file delta.
   A file's debt depends only on its text and its profile (report.py:32-46, 98). diff scores both refs with the base config
   (cli.py:196), so an untouched file scores the same on both sides. R: touched -35.2, scope 3492.8 -> 3457.6 = -35.2.
   S: both -25.0. **Replace with ADOPT NOW, info:** `  debt flow: fell X in n files, rose Y in m files
   (relocated share Y/X)`, JSON `debt_flow`. When the module set is the files that fell, OFS LINE07 reads
   "Y <= 0.2 X". Opt-in failure `[diff] max_relocated` (float, default unset). Add a WARNING `left scope: a -> b
   (debt d)` for a rename to an out-of-scope path (cli.py:197 keeps such a pair, and the row at :227 now reports d -> 0).
   Still open: a delete and re-add below git's 50 % rename similarity, and carriers that score no debt
   (module-level code, data tables). Cost about 25 + 40 lines.
4. **Coupling: REJECT for diff.** Every extraction raises fan-out and call depth. In S, resolve_mass gains 3 callees and
   one level of depth, and OFS judges S legitimate. Import coupling is already in `arch`. Revisit only together with item 2.
5. **Suppressions and config: ADOPT in three parts.**
   a. Backend ignore markers: **default-on FAIL** in diff and in gate `debt_check` (gate.py:1549) when the
      number of markers in a touched file rises: `added backend ignore marker path:line (text)`. Patterns:
      `(?i)#\s*(noqa\s*:\s*complexipy|complexipy\s*:\s*ignore)` and `#lizard\s+forgive`. Scan numerics are unchanged.
      Why default-on: a marker zeroes the metric silently and skips the reasoned `allow`. CI breaks only for a change that
      adds one. Cost about 35 + 40 lines.
   b. Config change: WARNING by default, FAIL under `[diff] strict = true`. When the head config differs, rescore the
      head tree under both configs: `  WARNING config changed: scope files N0 -> N1, head debt X (base cfg) ->
      Y (head cfg)`, JSON `config_change`. Strict fails when Y < X or when a base-scope file leaves scope. It is not a default
      failure: the base config already protects this diff's own verdict, and legitimate edits must stay mergeable.
      The extra scans run only when the config changed. Cost about 40 + 50 lines.
   c. New `allow` suppressions stay listed as rows, and they become failures under `strict = true`. Cost about 5 lines.
6. **`diff --moved`: DEFER.** `git diff --color-moved=zebra` already gives the line view. Function-level matching costs
   about 200 lines and has no calibration case. The shape row already shows when only the structure changed.

## Conserved quantity for item 1
Pick: the cognitive sum (Python) and sum(ccn - 1) (C++), shown beside params, function NLOC and function count, never as a ratio.
Reasons: the records already hold these numbers. The cognitive sum is the metric the threshold cuts, so "debt fell, sum flat" is
exactly the signature of a threshold cliff. The sum holds under a pure split of top-level blocks (S: 37 = 3 + 8 + 16 + 10) and under a move, and
an inline reverses the split. Extracting a nested block lowers the sum by the nesting surcharge, a partial real gain that the
reviewer sees as a delta. Rejected for now: an AST decision count over the whole file. It is exact under split, inline and move, and it
covers module-level code, but it needs the file texts and a new walk, and it misses the flattening that cognitive
complexity rightly rewards. It stays a python@2 candidate. C++ sum(ccn - 1) is the invariant already asserted at cpp_backend.py:270.
Measured with main's analyze and file_report (python@1) on a constructed function:
```
original      debt 16.0  fns 1  cognitive 23  params 1  fn nloc 27  decisions 12
pure split    debt  8.0  fns 3  cognitive 23  params 3  fn nloc 32  decisions 12
nested extr.  debt  2.0  fns 2  cognitive 15  params 2  fn nloc 30  decisions 12
```
Moving a function to another touched file changes none of these totals.

## Plan (one commit each)
- C1: 5a, a shared marker helper wired into cmd_diff and gate debt_check. Tests: the cognitive 60 -> 0 fixture in both
  spellings, a lizard `forgives` fixture, and an existing marker left unchanged that must pass.
- C2: items 1 and 3, the shape row, debt_flow and the left-scope warning. Tests: a split fixture keeps cognitive equal, and a move
  between two files gives relocated share 1.0.
- C3: the `[diff]` section (config.py TOP_KEYS, check `strict` bool and `max_relocated` in [0, 1]), the config-change
  rescore, and the strict wiring for 5b and 5c, plus the README diff section. Check: `config --check` output and diff exit codes
  stay byte-identical on every existing adopter config.
- Later (python@2, cpp@3): score a function that is missing from the backend output as unmeasured instead of 0, build the state-threading
  detector once a corpus exists, and add the whole-file decision count.

## Open questions for the user
1. Should an added backend ignore marker fail by default in diff and gate (recommended), or only warn? This is the only new
   default-on failure.
2. Should python@2 and cpp@3 close the marker hole in the scan numerics too, so that a marked function is scored anyway? That changes the
   numbers only where a marker exists.

Caller, not user: grep the adopter trees (pymrm, Peclet, DSMC; OFS is clean) for existing markers before C1 lands.
