# Proposal: a fairer code-health headline for Kokkos/HPC repos (cce-code-health)

Verbatim copy of the brief from suite-21 (Peclet liaison, SMM-TRS2), received 2026-11-28.

Approved direction by the user on 2026-11-28 (thread "Improve peclet-dem code health"). For the
cce-code-health maintainer session (it owns profiles; cpp@1 stays frozen). Numbers: cce-code-health
at commit 5b1d065, every repo's own `.codehealth/config.toml`, suite mains of 2026-11-28.

## What cpp@1 already gets right

Kernel lambdas are split out of their launchers, `if constexpr` and `#if` are measured on one
branch, two-loop nests get a level of credit, captures are charged only above 12. Keep all of it.

## Problem 1: "health" rewards splitting files and barely sees refactoring

`health` is an NLOC-weighted mean of per-file scores, each `10 - sum(min(w * count, cap))` plus
size and duplication penalties. Because counts are per file and capped, the same functions spread
over more files score better. Simulated: split every file over 700 NLOC into ~700-NLOC pieces with
the smells spread evenly, change no code:

| repo | health now | after split only | debt | params share | thin-launcher share |
|---|---|---|---|---|---|
| core | 8.49 | 8.67 | 521 | 19 % | 7 % |
| flow | 6.12 | 7.80 | 4291 | 47 % | 32 % |
| amr | 6.94 | 7.80 | 729 | 15 % | 8 % |
| voro | 6.81 | 7.68 | 1077 | 21 % | 6 % |
| pnm | 7.39 | 8.20 | 243 | 44 % | 31 % |
| dem | 6.38 | 7.79 | 1261 | 53 % | 35 % |
| morton | 9.74 | 9.74 | 19 | 21 % | 16 % |
| geom | 9.45 | 9.45 | 22 | 0 % | 0 % |
| coupling | 8.66 | 8.66 | 146 | 59 % | 32 % |

Conversely, dem's nine refactor campaigns cut cpp@0 debt 1872 -> 1403 (-25 %, brains 12 -> 6) while
health went 5.49 -> 5.63.

**Proposal 1.** Make **debt per kNLOC, reported per zone (U / H / K)**, the headline of `scan`, the
README badge (if any) and campaign reports. It is invariant to moving code between files. If a 1-10
number is wanted, derive it from debt density, not from capped per-file counts
(e.g. `10 * exp(-debt_per_kloc / 150)`: core 7.5, dem 5.8, morton 9.3; the constant is a choice,
calibrate on the suite). Keep the per-file display score as a hotspot hint only.

## Problem 2: thin SoA launchers dominate the debt

In Kokkos SoA code a launcher takes every View its kernel reads (`predictVelocity`: 20 params,
CCN 1, 9 NLOC, 15 debt, more than a CCN-25 kernel). The params metric is linear and uncapped, so in
dem 87 such launchers carry 35 % of all debt, in flow 32 %.

The smell is real (same-typed Views swap silently), so do not drop it; the fix in code is value
structs of Views (dem work order dem-s10). But its weight should not let one smell
outrank all control-flow debt.

**Proposal 2 (cpp@2).** Charge params at weight 1 up to 5 excess and 0.25 beyond (or cap the part
at 5 per function). dem 1261 -> ~1036 with the hard cap; the ranking of real complexity hotspots
then surfaces above the launchers. Keep `many_args` as a display smell.

## Problem 3: device-kernel branching measured like host code

Physics kernels (dem `solveOne` CCN 53, `hertzWallForces`) carry their case analysis in one body
because splitting them changes SASS or FMA pairing (dem playbook S7, S9). They are ratcheted already.

**Proposal 3 (config, no profile change).** Report zone K separately and gate it by ratchet only
(the current `ratchet.sh` already does); exclude zone K from any 1-10 headline, or show it as its own
number. Do not add suppressions for it: an unscored but ratcheted zone is more honest than hidden debt.

## Not proposed

- Per-zone profiles (rejected in CPP1_LAYERS.md: debts in different units cannot be summed).
- Excluding `examples/` (they are user-facing; their debt is small, 49 in dem).
