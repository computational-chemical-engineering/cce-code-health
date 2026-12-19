"""Review aids for `codehealth diff`: the shape of the touched code, the flow of debt between files,
files renamed out of scope and a changed config. Info only, except under the opt-in `[diff]` table
(`max_relocated`, `strict`; docs/briefs/antigaming-verdict.md).

Debt is the excess over per-function thresholds, so splitting a function scores a large fall while
the branching it contains stays. The shape row shows the totals a split conserves beside debt: the
function count, the summed complexity (Python: cognitive; C++: decisions = sum of CCN - 1, which the
kernel split also conserves), the summed parameters and the function NLOC. It carries no ratio and
judges nothing: OpenFlowsheet ddb2e96a fell in params and NLOC with cognitive flat, f8cd422e in debt
alone, and both were judged legitimate."""
from __future__ import annotations

COMPLEXITY = {"python": ("cognitive", lambda f: f["cognitive"]),
              "cpp": ("decisions", lambda f: f["ccn"] - 1)}


def shape(reports: dict[str, dict], language_of) -> dict[str, dict]:
    """{language: {functions, <complexity>, params, function_nloc}} over `reports`."""
    out: dict[str, dict] = {}
    for path, r in reports.items():
        lang = language_of(path)
        key, measure = COMPLEXITY[lang]
        s = out.setdefault(lang, {"functions": 0, key: 0, "params": 0, "function_nloc": 0})
        for f in r["functions"]:
            s["functions"] += 1
            s[key] += measure(f)
            s["params"] += f["params"]
            s["function_nloc"] += f["nloc"]
    return out


def shape_compare(rb: dict, rh: dict, language_of) -> dict[str, dict]:
    """{language: {"base": shape, "head": shape}}; a language present on one side only reads 0 on the other."""
    sb, sh = shape(rb, language_of), shape(rh, language_of)
    return {lang: {"base": sb.get(lang) or dict.fromkeys(sh[lang], 0),
                   "head": sh.get(lang) or dict.fromkeys(sb[lang], 0)}
            for lang in sorted({*sb, *sh})}


def shape_rows(cmp: dict[str, dict]) -> list[str]:
    rows = []
    for lang, x in cmp.items():
        b, h = x["base"], x["head"]
        key = COMPLEXITY[lang][0]
        rows.append(f"  shape (touched, {lang}): functions {b['functions']} -> {h['functions']}, "
                    f"{key} {b[key]} -> {h[key]}, params {b['params']} -> {h['params']}, "
                    f"function nloc {b['function_nloc']} -> {h['function_nloc']}")
    return rows


def debt_flow(rb: dict, rh: dict, changes) -> dict:
    """Debt that fell and rose per touched file pair, and the relocated share rose / fell (None
    when nothing fell). A move between touched files gives share 1.0."""
    fell = rose = 0.0
    nf = nr = 0
    for _, bp, hp in changes:
        d = (rh[hp]["debt"] if hp in rh else 0.0) - (rb[bp]["debt"] if bp in rb else 0.0)
        if d < -1e-9:
            fell, nf = fell - d, nf + 1
        elif d > 1e-9:
            rose, nr = rose + d, nr + 1
    return {"fell": round(fell, 3), "fell_files": nf, "rose": round(rose, 3), "rose_files": nr,
            "relocated_share": round(rose / fell, 3) if fell > 1e-9 else None}


def debt_flow_row(flow: dict) -> list[str]:
    if not (flow["fell_files"] or flow["rose_files"]):
        return []
    share = "" if flow["relocated_share"] is None else f" (relocated share {flow['relocated_share']:.2f})"
    return [f"  debt flow: fell {flow['fell']:.1f} in {flow['fell_files']} file(s), rose {flow['rose']:.1f} "
            f"in {flow['rose_files']} file(s){share}"]


def left_scope(rb: dict, changes, in_scope) -> list[dict]:
    """Renames from an in-scope path to an out-of-scope one: their debt leaves the score."""
    return [{"from": bp, "to": hp, "debt": rb[bp]["debt"]} for _, bp, hp in changes
            if bp and hp and bp != hp and bp in rb and not in_scope(hp)]


def _config_data(repo, ref: str | None) -> dict | None:
    import tomllib  # noqa: PLC0415
    from . import config, gitio  # noqa: PLC0415
    if ref is None and not (repo / config.CONFIG_PATH).is_file():
        return None
    text = gitio.read_files(repo, ref, [config.CONFIG_PATH]).get(config.CONFIG_PATH)
    try:
        return None if text is None else tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        return {"invalid": text}


def config_change(repo, base: str, head: str | None, cfg, analyze_ref) -> dict | None:
    """When the config's content differs between base and head: the head tree scored under the base
    config and under the head config (whole scope), and the base-scope files the head config drops.
    `diff` judges with the base config, so this is what the change does to later diffs."""
    from . import config  # noqa: PLC0415
    if _config_data(repo, base) == _config_data(repo, head):
        return None
    try:
        hcfg = config.load(repo, head)
    except ValueError as exc:
        return {"error": str(exc)}
    rb, rh = analyze_ref(repo, head, cfg), analyze_ref(repo, head, hcfg)
    return {"scope_files": [len(rb), len(rh)],
            "head_debt": [round(sum(r["debt"] for r in rb.values()), 3), round(sum(r["debt"] for r in rh.values()), 3)],
            "left_scope": sorted(set(rb) - set(rh))}


def config_change_row(cc: dict) -> str:
    if "error" in cc:
        return f"  WARNING config changed: head config invalid ({cc['error']})"
    (n0, n1), (x, y) = cc["scope_files"], cc["head_debt"]
    return (f"  WARNING config changed: scope files {n0} -> {n1}, head debt {x:.1f} (base cfg) -> "
            f"{y:.1f} (head cfg)")


def strict_config_failures(cc: dict) -> list[str]:
    """[diff] strict: a config change may not lower the head's debt or drop a file from scope."""
    if "error" in cc:
        return [f"config change (strict): head config invalid ({cc['error']})"]
    out = [f"config change (strict): {p} leaves scope" for p in cc["left_scope"]]
    x, y = cc["head_debt"]
    if y < x - 1e-9:
        out.append(f"config change (strict): head debt {x:.1f} -> {y:.1f} under the head config")
    return out
