# cpp@2 design (think, 2026-11-28)

Brief docs/briefs/cpp2-design.md, proposal docs/briefs/cpp2-proposal.md. Prototype on the cpp@1 base scans of
the nine clones (tool 5b1d065), scratch `cpp2/proto/`: headline.py, calib.py, ranks.py, g1split.py.

## 1. Headline: density of function debt, C++ only, no file smells

Decision: `score = 10 * exp(-rho / k)`, `rho = 1000 * D / N`, over the functions whose profile has a
`headline_k` (today only cpp@2), minus excluded zones (section 3). D = sum of their debt (report.py
`function_debt`), N = sum of their `nloc` (function NLOC, as zone rows use). k = 260. File smells do not
enter. `totals.health` and the per-file display score stay as they are (hotspot hint).
- Function NLOC, not file NLOC: exact under any move of functions between files (prototype G1 split: delta
  0.000 in all nine repos, with and without zone device), defined for device code, which has no files, and
  the zone rows' `debt_per_kloc` definition. File NLOC grows with each split (includes, namespaces). cpp@1
  kernel NLOC is a partition (cpp_backend.py:293-299), so N counts no line twice.
- File smells out: any size or duplication term is split-variant by construction (DECISIONS.md:10). They stay
  in `totals.file_smells` and in the gate's new-file-smell check (report.py `new_file_smells`).
- Python part: not in the headline. python@0/1 have no k and their debt is in other units (cognitive, bumps,
  boolops; python@0 uncalibrated), the argument that rejected per-zone profiles. It stays in `totals.debt`,
  the zone rows and the gate (dem: 40 Python functions, 1372 NLOC, debt 119.0). A future profile with its own
  k joins by exchange rate: `score = 10 * exp(-1000 * sum_p(D_p / k_p) / N)`, reported `k = D / sum_p(D_p/k_p)`.
  Rejected: pooling Python debt under the C++ k; a weighted mean of a C++ score and the legacy health.
- k rule (stated before calibration): k = median_i(rho_i) / ln(10 / median_i(H_i)), rounded to the nearest 10,
  over the nine repos at the reference mains; rho_i = cpp@2 density over all zones, H_i = cpp@1 `totals.health`
  (CPP2_STATE.md table, median 7.39). The suite median keeps its familiar number, so a switch to cpp@2 reads
  as neither a gain nor a loss. Prototype: median rho 78.25 (dem), k_exact 258.7, k = 260. Rejected: k = 150
  (proposal's example): suite median 5.93, a 1.5-point drop with no code change.
  Sensitivity: d(score) = -score * d(rho)/k; at the median a 10 % debt cut gives +0.22.

## 2. Params: soft knee at excess 5, weight 0.25 beyond (confirmed)

Decision: a general per-metric knee field, used for params only. Rejected: hard cap at 5 (zero gradient beyond
10 params, so a launcher growing from 11 to 30 params is invisible to diff and gate; DECISIONS.md:10 rejected
caps for that reason; it saves only 51 more debt in dem: 937.7 vs 988.7). Rejected: a params-only branch
(same code, but a metric name hard-coded in `function_debt`). No knee for captures: 1.6 % (dem), 3.0 % (flow),
3.5 % (pnm) of C++ debt.

G3 will miss as written (prototype): dem params share 48.3 % (> 35 %), pnm thin in top 20 = 7 (> 4); dem top
20 passes (8 -> 0). Mechanism: 427 of dem's 631 params debt lies below the knee (133 functions over 5 params,
83 of them at excess <= 4), so no knee at 5 reaches it; even the hard cap leaves 45.5 %; only a lower base
weight passes (0.25 flat: 23.6 %), which quarters the charge of every 6-10-parameter function and is outside
the approved proposal. pnm has 34 debt-carrying C++ functions and its 20th carries 3.0, so its top 20 reaches
into the launcher tail (0.25 flat still leaves 5). The stated aim (launchers do not outrank control flow) is
gated by G3b instead. Record G3 as a miss; changing the base weight needs the user.

## 3. Headline zones: top-level `[headline]`, key `exclude_zones`

Decision: `[headline]` table, `exclude_zones = ["device"]` (names of `[[zones]]` zones). Rejected: a per-rule
`headline = false` in `[[zones]]` (rules are matchers and several share a name; the flag belongs to the zone);
an include list (a zone added later would silently leave the headline). Excluded zones keep their rows, debt,
gate and their own score. Both names are public: file a Desk card (as cce-zones-name) before release.

## 4. Frozen-profile safety

Decision: frozen PROFILES entries untouched; new fields default to no-ops (`knees = {}`, `headline_k = None`);
`function_debt` takes the knee branch only `if m in p.knees`, the old expression otherwise; the `headline` key,
zone `score`, SCAN token and zone column appear only when a profile with `headline_k` is active; `[headline]`
is a config error otherwise, so cpp@0/1 and python@0/1 configs cannot reach new code. SCAN_SCHEMA stays 1
(keys added, none changed). Rejected: always emitting `headline` (null for frozen profiles): breaks G0.

## 5. Other

- The headline is display only, never gated (DECISIONS.md:10). diff and gate add nothing: a density over the
  touched files is not the repo's. Under cpp@2 their debt values carry the knee.
- Switching cpp@1 -> cpp@2 is a config change: diff reads the base config, so the switching commit is judged
  under cpp@1; Peclet's ratchet baseline must be re-taken at the switch.
- Zone migration: marking a host function KOKKOS_FUNCTION moves its debt out of a headline that excludes
  device. Zone rows and gate still see it; the headline reports its `fn_nloc` so its coverage is visible.
- Added 2026-11-28 after landing (peclet-health report): rule `param_names` (cpp_backend.param_names).
  Parameter names for captures come from lizard's `full_parameters` (last word, no attributes, default
  or extents), not `parameters` (first word of a qualified template type: `Kokkos`). Captures only;
  the params count stays lizard's. dem C++ debt 988.7 -> 1028.2, k_exact 258.7 -> 269.1 (CPP2_STATE).
- The proposal's k = 150 numbers (core 7.5, dem 5.8) used file NLOC over all languages (dem 81.28/kNLOC).

## Spec

Profile (profiles.py): `knees: dict = {}` (metric -> (knee_excess, weight_beyond)); `headline_k: float | None
= None`. `PROFILES["cpp@2"] = replace(PROFILES["cpp@1"], name="cpp@2", knees={"params": (5, 0.25)},
headline_k=260.0)`; nothing else changes. Docstring: cpp@2 = cpp@1 + params knee + density headline.

Debt (report.py `function_debt`): for e = value - threshold > 0 and not allowed: if m in p.knees, with
(K, w2) = p.knees[m]: `part = w_m * min(e, K) + w2 * max(0, e - K)`; else the present expression
`p.weights[m] * excess`, untouched. Then `round(part, 3)` as now. Params: p <= 5: 0; 6..10: p - 5;
> 10: 5 + 0.25 (p - 10). A 20-parameter CCN-1 launcher: 7.5 (cpp@1 15), below a CCN-25 function (15).

Headline set: functions of files whose `cfg.profile_for(path).headline_k` is set, whose `zone` (when zones
exist) is not in `exclude_zones`; zone "-" is always in. N = sum nloc, D = sum debt.
`totals.headline` (appended last, only when active) = {"score": round(10*exp(-1000*D/N/k), 2) if N else None (review 2026-11-28; was 10.0),
"debt": round(D, 2), "fn_nloc": N, "debt_per_kloc": round(1000*D/N, 2) if N else 0.0, "k": k,
"exclude_zones": [names in config order]}. `group_totals` rows get the same object (totals per group).
Zone rows (zones.py `zone_totals`): `"score"` appended last, same formula over the zone's headline-profile
functions (exclusion ignored: an excluded zone shows its own number), `null` when it has none.
Text: SCAN line, before `health`: `headline 7.40 (78.25/kNLOC of 12635 fn NLOC, k 260), ` and with an
exclusion `..., k 260, out: device), `. Zone table: a `score` column after `health` (`-` for null).

Config (config.py): `HEADLINE_KEY = "headline"` named once, added to TOP_KEYS. parse and --check errors:
not a table; a key other than `exclude_zones`; not a list of strings; a repeated name; a non-empty
exclude_zones without `[[zones]]`; two active profiles with different k; a name that is not a
zone name (or is "-"); every zone excluded; no active profile with `headline_k`. --check info line:
`headline: k 260 (cpp@2), zones out: device`. Without `[headline]` nothing is printed.


## Prototype numbers (cpp@1 base scans; cpp@2 = knee 5/0.25, k 260; C++ functions)

| repo | C++ debt cpp@1 -> cpp@2 | params share | fn NLOC | rho | score | score, device out | cpp@1 health |
|---|---|---|---|---|---|---|---|
| amr | 712.3 -> 710.1 | 14.9 % | 12367 | 57.4 | 8.02 | 8.04 | 6.94 |
| core | 505.3 -> 505.3 | 20.0 % | 10036 | 50.3 | 8.24 | 8.27 | 8.49 |
| coupling | 86.5 -> 64.0 | 68.0 % | 486 | 131.7 | 6.03 | 9.32 | 8.66 |
| dem | 1141.7 -> 988.7 | 48.3 % | 12635 | 78.3 | 7.40 | 7.36 | 6.38 |
| flow | 4073.3 -> 3660.1 | 41.4 % | 41083 | 89.1 | 7.10 | 7.29 | 6.12 |
| geom | 6.0 -> 6.0 | 0 % | 464 | 12.9 | 9.51 | 9.51 | 9.45 |
| morton | 19.0 -> 19.0 | 21.1 % | 1266 | 15.0 | 9.44 | 9.43 | 9.74 |
| pnm | 243.0 -> 215.2 | 36.4 % | 2479 | 86.8 | 7.16 | 8.20 | 7.39 |
| voro | 1015.8 -> 991.8 | 16.4 % | 11182 | 88.7 | 7.11 | 7.61 | 6.81 |
| dem 548c66b | 1545.0 -> 1326.8 | 35.7 % | 12010 | 110.5 | 6.54 | 6.19 | 6.31 |

G2 prototype: dem +0.86 (all zones), +1.17 (device out); cpp@1 +0.07. Thin (ccn <= 3) among debt-carrying
top 5 / top 10, cpp@1 -> cpp@2: pnm 1 -> 0 / 2 -> 1, dem 0 -> 0 / 2 -> 0, amr, core, flow, voro 0 -> 0 / 0 -> 0.
- Added 2026-11-29 (Desk card cce-cpp2-numbers, user chose A: k 260, arrays counted): rule `array_params`
  (cpp_backend.param_count). params also counts the declarators lizard 1.26 drops because they end in an
  extent (`const double w[3]`, `double (&w)[N]`, `[[attr]] int u[4]`); lizard's own count is kept for the
  rest. Nine clones at HEAD 2026-11-29: cpp@0/cpp@1 byte-identical; cpp@2 debt core 521.3 -> 567.3,
  voro 997.8 -> 1049.0, flow 3723.6 -> 3779.3, amr +4.2, pnm +1.0, rest unchanged; headline core
  8.23 -> 8.09, voro 7.09 -> 6.96, flow 7.09 -> 7.06; suite median 7.31 (dem) and k_exact 269.1 unchanged.
- cpp@3 opened 2026-12-22 (not frozen) with rule `declarator_lists` (cpp_kernels._listed, _bindings;
  peclet-health's gaming audit). cpp@1 and cpp@2 see one name per declaration, so packing locals into
  `T a = x, b = y;` hid captures (dem 4d3fc55: 7 names, 3.5 units). cpp@3 reads whole declarations and
  structured bindings; packed and split forms give the same count (tests/test_cpp3.py). Nine clones at HEAD
  2026-12-22, whole repos with tests: cpp@0 to cpp@2 records identical, only captures differ in cpp@3.
  Captures debt cpp@2 -> cpp@3: flow 128.5 -> 307.5, pnm 10.5 -> 44.5, voro 17.0 -> 43.0, dem 46.0 -> 65.5,
  coupling 12.5 -> 17.5, core 0 -> 0.5, amr 11.0 -> 10.5; score flow 6.62 -> 6.56, pnm 6.98 -> 6.93,
  voro 6.15 -> 6.12, dem 6.65 -> 6.63, coupling 6.03 -> 5.79. Accepted misses: function pointers,
  `(x) = ...`, `struct P {...} a, b;`, `Mesh<D>::template R<T>`; members of a struct declared inside a
  body count as its locals. Names are not scoped by block, as before. k (260) to be rechecked at the freeze.
- cpp@3 candidates from the same audit: lambda bodies that are not kernels are charged to the enclosing
  function, so turning them into methods of a local struct lowers debt (amr 25fa7be, 20.8 units).
- cpp@3 candidate (user, Desk card cce-antigaming-markers A, 2026-12-19): score code lizard drops for
  `#lizard forgive` (also `forgive(...)`) and after a comment containing GENERATED CODE, for example by
  blanking those comments before lizard runs. cpp@0 to cpp@2 keep lizard's behaviour; `diff` and the gate
  fail an added marker (eed1215).
