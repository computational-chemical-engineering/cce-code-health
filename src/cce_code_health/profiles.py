"""Metric profiles. A profile is frozen once released; change it by adding a new one.

python@0 is uncalibrated (weights chosen by hand). python@1 (frozen in v0.4.0;
docs/py1/design.md) takes CodeScene's observed flag levels as thresholds (cognitive > 9,
bumps > 1, params > 4, boolops > 1), measures bumps as runs and boolops in conditions only
(py_rules), and adds two metrics: state_writes (channels a method writes, classstate.py) and
clones (statements in intra-file AST clones, pyclones.py). Weights are python@0's.

cpp@0 (C++, experimental) is uncalibrated too: thresholds and weights by analogy with
python@0, with cyclomatic complexity (lizard's CCN) in place of cognitive complexity. A
brain function there has CCN > 25 and NLOC > 70.

cpp@1 (frozen in v0.3.0, after a Peclet run) keeps cpp@0's numbers, adds the metric captures
(> 12, w0.5) and changes what is measured (cpp_rules; docs/CPP1_LAYERS.md).

cpp@2 = cpp@1 + a soft knee on params (weight 1 up to 5 over the threshold, 0.25 beyond) + a
density headline score (totals.headline, k 260; docs/cpp2/design.md).

cpp@3 (open, not frozen: its numbers can still change) = cpp@2 + captures that do not depend on
how locals are written (rule declarator_lists).
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace

# Function metrics that carry debt, in report order (Python; each profile names its own).
METRICS = ("cognitive", "nloc", "nesting", "bumps", "params", "boolops")
CPP_METRICS = ("ccn", "nloc", "nesting", "params")
CPP1_METRICS = CPP_METRICS + ("captures",)    # captures: kernel lambdas only (cpp@1 rule 4)
PY1_METRICS = METRICS + ("state_writes", "clones")


@dataclass(frozen=True)
class Profile:
    name: str
    # Debt per function = sum_m weight[m] * max(0, value[m] - threshold[m]).
    thresholds: dict = field(default_factory=dict)
    weights: dict = field(default_factory=dict)
    # A "brain" function has brain_metric > brain_threshold and nloc > brain_nloc
    # (gate: no new brain functions).
    brain_threshold: int = 40
    brain_nloc: int = 70
    varargs_params: int = 3        # *args and **kwargs each count as this many params
    large_file_nloc: int = 1000
    huge_file_nloc: int = 2000
    dup_window: int = 8            # normalised lines per duplicate window
    dup_fraction: float = 0.10     # file smell above this duplicated-line fraction
    language: str = "python"       # backend; config.EXTENSIONS maps file suffixes to languages
    metrics: tuple = METRICS       # debt-carrying function metrics, in report order
    brain_metric: str = "cognitive"
    # Flat registration tables (Python binding modules): their length is not a smell, so
    # nloc carries no debt and does not make them brain functions. Matched on the last
    # component of the qualified name.
    table_functions: frozenset = frozenset()
    # C++ measurement rules beyond cpp@0 (docs/CPP1_LAYERS.md): "preprocess" measures one
    # branch per #if group and does not count `if constexpr` as a decision or a level;
    # "loop_credit" counts a nesting path that holds two loops or more one level less.
    cpp_rules: frozenset = frozenset()
    # "kernels" (cpp@1 rule 3): lambdas introduced by these macros, or passed in brackets to
    # these calls, are scored as functions of their own (cpp_kernels).
    kernel_macros: tuple = ()
    kernel_calls: tuple = ()
    # cpp@1 rule (4): kernel macros whose lambda captures *this (one capture).
    kernel_this_macros: tuple = ()
    # Python measurement rules beyond python@0 (docs/py1/design.md): "bump_runs" counts bumps
    # as runs of statements at level >= 2; "cond_boolops" counts boolean operators in if, elif
    # and while conditions and match guards only; "state" measures state_writes per method and
    # per class; "clones" measures statements in intra-file AST clones.
    py_rules: frozenset = frozenset()
    class_state_threshold: int = 8   # display smell class_state above this class state_writes
    clone_window: int = 3            # statements per clone window
    clone_min_nodes: int = 30        # AST nodes per clone window
    # metric -> (knee_excess, weight_beyond): the excess over the threshold is charged at
    # weights[m] up to knee_excess and at weight_beyond past it (cpp@2). {} = linear.
    knees: dict = field(default_factory=dict)
    # Density headline (cpp@2): score = 10 * exp(-1000 * debt / fn_nloc / headline_k). None: no headline.
    headline_k: float | None = None


PROFILES = {
    "python@0": Profile(
        name="python@0",
        thresholds=dict(cognitive=15, nloc=70, nesting=3, bumps=2, params=5, boolops=2),
        weights=dict(cognitive=1.0, nloc=0.1, nesting=3.0, bumps=2.0, params=1.0, boolops=1.0),
    ),
    "cpp@0": Profile(
        name="cpp@0",
        thresholds=dict(ccn=10, nloc=70, nesting=3, params=5),
        weights=dict(ccn=1.0, nloc=0.1, nesting=3.0, params=1.0),
        brain_threshold=25, language="cpp", metrics=CPP_METRICS, brain_metric="ccn",
        table_functions=frozenset({"NB_MODULE", "PYBIND11_MODULE", "BOOST_PYTHON_MODULE"}),
    ),
}
# Frozen in v0.3.0 after the Peclet nine-repo trial (docs/CPP1_LAYERS.md). Thresholds and weights of cpp@0, plus captures
# (> 12, weight 0.5; the capture count alone, params are charged on their own; 12 after the
# Peclet trial: > 8 flagged 17.5 % of kernels, > 12 flags 6.1 %, docs/CPP1_LAYERS.md).
_CPP0 = PROFILES["cpp@0"]
PROFILES["cpp@1"] = replace(
    _CPP0, name="cpp@1", metrics=CPP1_METRICS,
    thresholds=dict(_CPP0.thresholds, captures=12), weights=dict(_CPP0.weights, captures=0.5),
    cpp_rules=frozenset({"preprocess", "loop_credit", "kernels"}),
    kernel_macros=("KOKKOS_LAMBDA", "KOKKOS_CLASS_LAMBDA"), kernel_this_macros=("KOKKOS_CLASS_LAMBDA",),
    kernel_calls=("parallel_for", "parallel_reduce", "parallel_scan"))

# python@1 (docs/py1/design.md): thresholds at CodeScene's flag levels, python@0's weights.
_PY0 = PROFILES["python@0"]
PROFILES["python@1"] = replace(
    _PY0, name="python@1", metrics=PY1_METRICS,
    thresholds=dict(_PY0.thresholds, cognitive=9, bumps=1, params=4, boolops=1, state_writes=0, clones=0),
    weights=dict(_PY0.weights, state_writes=0.5, clones=0.2),
    py_rules=frozenset({"bump_runs", "cond_boolops", "state", "clones"}))

# cpp@2 (docs/cpp2/design.md): cpp@1, params charged 1.0 per excess up to 5 and 0.25 beyond,
# a density headline (k 260, calibrated so the suite median stays at its cpp@1 value), and captures
# that read parameter names from the declarators (rule param_names; lizard names `ns::T<..> x` `ns`).
# Rule array_params: params also counts the declarators lizard drops for ending in an extent (`w[3]`).
PROFILES["cpp@2"] = replace(PROFILES["cpp@1"], name="cpp@2", knees={"params": (5, 0.25)}, headline_k=260.0,
                            cpp_rules=PROFILES["cpp@1"].cpp_rules | {"param_names", "array_params"})

# cpp@3 (docs/cpp2/design.md, "cpp@3"): cpp@2, and captures read whole declarations (rule
# declarator_lists), so packing locals as `T a = x, b = y;` hides nothing. Open: not frozen yet.
PROFILES["cpp@3"] = replace(PROFILES["cpp@2"], name="cpp@3",
                            cpp_rules=PROFILES["cpp@2"].cpp_rules | {"declarator_lists"})


def get(name: str) -> Profile:
    try:
        return PROFILES[name]
    except KeyError:
        raise ValueError(f"unknown metric profile {name!r}; known: {sorted(PROFILES)}") from None
