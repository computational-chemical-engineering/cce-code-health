"""codehealth command line. Exit codes: 0 pass, 1 regression, 2 tool error."""
from __future__ import annotations

import argparse
import ast
import fcntl
import importlib.metadata
import json
import re
import sys
import warnings
from datetime import datetime, timezone
from pathlib import Path

import tempfile

from . import __version__, architecture, config, coupling, flow, gitio, zones
from . import gate as gatemod
from .hook import cmd_hook
from .duplication import duplicated_lines
from .report import class_state_rises, new_brains, new_file_smells
from .python_backend import analyze
from .report import file_report

EPS = 1e-9
_NOTED: set = set()     # (path, line, message) of SyntaxWarnings already noted in this run


def _syntax_notes(texts: dict[str, str]) -> None:
    """One stderr line per SyntaxWarning (e.g. an invalid escape) in a Python file, naming the
    file, once per run. Every other parse runs with SyntaxWarning ignored (main), which would
    otherwise print `<unknown>:LINE` once per parse site and ref."""
    for path, text in texts.items():
        if not path.endswith((".py", ".pyi")):
            continue
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always", SyntaxWarning)
            try:
                compile(text, path, "exec", ast.PyCF_ONLY_AST)
            except (SyntaxError, ValueError):
                continue
        for w in caught:
            key = (path, w.lineno, str(w.message))
            if issubclass(w.category, SyntaxWarning) and key not in _NOTED:
                _NOTED.add(key)
                print(f"codehealth: note: {path}:{w.lineno}: {w.message} (SyntaxWarning; "
                      "the file is still scored)", file=sys.stderr)


def _load(a, repo: Path, ref: str | None) -> config.Config:
    """The repo's config at ref, or a trial config file (scan, hotspots) for a read-only look."""
    path = getattr(a, "trial_config", None)
    if path:
        return config.parse(Path(path).read_text(), f"trial:{path}")
    return config.load(repo, ref)


def analyze_ref(repo: Path, ref: str | None, cfg: config.Config,
                only: set[str] | None = None) -> dict[str, dict]:
    """Reports for in-scope files at ref (None = worktree). Duplication uses the whole scope
    of each language. The backend follows the file's profile (config.EXTENSIONS)."""
    files = [p for p in gitio.ls_files(repo, ref) if cfg.in_scope(p)]
    texts = gitio.read_files(repo, ref, files)
    _syntax_notes(texts)
    dup: dict[str, int] = {}
    for p in [cfg.profile, *cfg.other_profiles.values()]:
        group = {k: v for k, v in texts.items() if cfg.profile_for(k) is p}
        if p.language == "cpp":
            from .cpp_backend import blank_comments  # noqa: PLC0415 (optional backend)
            group = {k: blank_comments(v) for k, v in group.items()}
        dup.update(duplicated_lines(group, p.dup_window))
    out = {path: file_report(_analyze(path, texts[path], cfg.profile_for(path)), dup.get(path, 0),
                             cfg.profile_for(path))
           for path in files if path in texts and (only is None or path in only)}
    if cfg.zones:
        zones.annotate(out, cfg.zones, texts)
    return out


def new_errors(rb: dict[str, dict], rh: dict[str, dict], changes) -> list[str]:
    """Head files whose analysis failed (parse, complexipy, lizard) while their base version's
    did not: such a file scores 0 debt, so the debt ratchet must not count it as clean."""
    return [f"{hp}: analysis error: {rh[hp]['error']}" for _, bp, hp in changes
            if hp in rh and rh[hp]["error"] and not (bp in rb and rb[bp]["error"])]


# Backend ignore markers: complexipy drops a function whose def line carries one (cognitive 0); lizard
# drops the function after `#lizard forgive` (also `forgive(...)`, not `forgives(...)`, which only
# silences its own warnings) and stops reading a file at a comment containing GENERATED CODE. Either
# would score as a debt fall, so a touched file may not gain one (docs/briefs/antigaming-verdict.md).
IGNORE_MARKERS = {
    "python": re.compile(r"(?i)#\s*(?:noqa\s*:\s*complexipy|complexipy\s*:\s*ignore)"),
    "cpp": re.compile(r"(?://|/\*)\s*#lizard forgive(?!s\(| global)|GENERATED CODE"),
}


def _marker_lines(text: str, pattern) -> list[tuple[int, str]]:
    return [(i, ln.strip()) for i, ln in enumerate(text.splitlines(), 1) if pattern.search(ln)]


def new_ignore_markers(repo: Path, base: str, head: str | None, cfg: config.Config, changes) -> list[str]:
    """Backend ignore markers a touched in-scope file gained (by count, against its base version):
    one failure per head marker line whose text the base file does not carry as often."""
    pairs = [(bp, hp) for _, bp, hp in changes if hp and cfg.in_scope(hp)]
    old = gitio.read_files(repo, base, [bp for bp, _ in pairs if bp])
    new = gitio.read_files(repo, head, [hp for _, hp in pairs])
    out = []
    for bp, hp in pairs:
        pattern = IGNORE_MARKERS.get(cfg.profile_for(hp).language)
        if pattern is None or hp not in new:
            continue
        before = [t for _, t in _marker_lines(old.get(bp or "", ""), pattern)]
        for line, text in _marker_lines(new[hp], pattern):
            if text in before:
                before.remove(text)
            else:
                out.append(f"{hp}:{line}: added backend ignore marker ({text[:60]}); the backend would "
                           f"drop the code and score it 0 (use `allow <smell> -- reason`)")
    return out


def _analyze(path: str, text: str, p):
    if p.language == "cpp":
        from .cpp_backend import analyze as analyze_cpp  # noqa: PLC0415 (needs lizard)
        return analyze_cpp(path, text, p)
    return analyze(path, text, p.varargs_params, p.py_rules, p.clone_window, p.clone_min_nodes)


def totals(reports: dict[str, dict], cfg: config.Config | None = None) -> dict:
    nloc = sum(r["nloc"] for r in reports.values())
    debt = sum(r["debt"] for r in reports.values())
    health = sum(r["health"] * r["nloc"] for r in reports.values()) / nloc if nloc else 10.0
    fns = [f for r in reports.values() for f in r["functions"]]
    out = {"files": len(reports), "functions": len(fns), "nloc": nloc,
            "debt": round(debt, 2), "debt_per_kloc": round(1000 * debt / nloc, 2) if nloc else 0.0,
            "health": round(health, 2),
            "functions_with_debt": sum(f["debt"] > 0 for f in fns),
            "brain_functions": sum(f["brain"] for f in fns),
            "file_smells": sum(len(r["file_smells"]) for r in reports.values()),
            "errors": sum(r["error"] is not None for r in reports.values())}
    head = zones.headline(reports, cfg) if cfg is not None else None
    if head is not None:
        out["headline"] = head
    return out


SCAN_SCHEMA = 1     # scan JSON layout, documented in README "Scan JSON"; bumped on any breaking change


def group_totals(reports: dict[str, dict], depth: int, cfg: config.Config | None = None) -> dict[str, dict]:
    """totals() per directory prefix of `depth` path components (a file in a shallower
    directory is grouped under its own directory)."""
    if depth < 1:
        raise ValueError("--group-depth must be >= 1")
    by: dict[str, dict] = {}
    for path, r in reports.items():
        parts = path.split("/")[:-1]
        by.setdefault("/".join(parts[:depth]) or ".", {})[path] = r
    return {g: totals(rs, cfg) for g, rs in sorted(by.items())}


def backends() -> dict:
    """Installed versions of the metric backends (scores depend on them; None: not installed)."""
    out = {}
    for name in ("complexipy", "lizard"):
        try:
            out[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            out[name] = None
    return out


def meta(repo: Path, cfg: config.Config, **extra) -> dict:
    langs = {"profiles": {k: p.name for k, p in cfg.other_profiles.items()}} if cfg.other_profiles else {}
    return {"tool": "cce-code-health", "version": __version__, "backends": backends(),
            "profile": cfg.profile.name, **langs, "config": cfg.source, "repo": repo.name, **extra}


def write_json(path: str | None, data: dict) -> None:
    if path:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(json.dumps(data, indent=1))


def cmd_scan(a) -> int:
    repo = Path(a.repo).resolve()
    ref = gitio.rev(repo, a.ref) if a.ref else None
    cfg = _load(a, repo, ref)
    reports = analyze_ref(repo, ref, cfg)
    t = totals(reports, cfg)
    groups = group_totals(reports, a.group_depth, cfg) if a.group_depth else None
    zt = zones.zone_totals(reports, cfg.zones, cfg) if cfg.zones else None
    write_json(a.json, {"meta": meta(repo, cfg, ref=ref or "worktree", schema=SCAN_SCHEMA), "totals": t,
                        "files": reports, **({"groups": groups} if groups is not None else {}),
                        **({"zones": zt} if zt is not None else {})})
    print(f"{'file':60} {'nloc':>6} {'debt':>8} {'health':>6}  file smells")
    for r in sorted(reports.values(), key=lambda r: -r["debt"])[:a.top]:
        print(f"{r['path'][-60:]:60} {r['nloc']:6} {r['debt']:8.1f} {r['health']:6.1f}  {','.join(r['file_smells'])}")
    if groups is not None:
        print(f"\n{'group (depth ' + str(a.group_depth) + ')':60} {'nloc':>6} {'debt':>8} {'health':>6} "
              f"{'files':>5} {'brain':>5}")
        for g, x in sorted(groups.items(), key=lambda kv: -kv[1]["debt"]):
            print(f"{g[-60:]:60} {x['nloc']:6} {x['debt']:8.1f} {x['health']:6.1f} {x['files']:5} "
                  f"{x['brain_functions']:5}")
    if zt is not None:
        print("\n" + "\n".join(zones.table(zt)))
    h = t.get("headline")
    head = "" if h is None else (
        f"headline {'-' if h['score'] is None else format(h['score'], '.2f')} ({h['debt_per_kloc']}/kNLOC of {h['fn_nloc']} fn NLOC, k {h['k']:g}"
        + (f", out: {', '.join(h['exclude_zones'])}" if h["exclude_zones"] else "") + "), ")
    print(f"SCAN {repo.name}@{(ref or 'worktree')[:10]} profile={cfg.label()}: "
          f"{t['files']} files, {t['nloc']} NLOC, debt {t['debt']} ({t['debt_per_kloc']}/kNLOC), "
          f"{head}health {t['health']}, functions with debt {t['functions_with_debt']}/{t['functions']}, "
          f"brain {t['brain_functions']}, file smells {t['file_smells']}, errors {t['errors']}")
    return 0


def _json_out(path: str) -> str:
    """argparse type of --json: an output file, never an existing directory (scan, diff and
    the others take no path argument, so `--json src/pkg` meant the tree, not the report)."""
    if Path(path).is_dir():
        raise argparse.ArgumentTypeError(f"{path} is a directory; --json takes the report file to "
                                         f"write (the repository is chosen with --repo)")
    return path


def cmd_diff(a) -> int:
    repo = Path(a.repo).resolve()
    head = gitio.rev(repo, a.head) if a.head else None
    base = gitio.merge_base(repo, a.base, head or "HEAD")
    cfg = config.load(repo, base)                    # base config: a change cannot loosen it
    ch = [c for c in gitio.changes(repo, base, head)
          if (c[1] and cfg.in_scope(c[1])) or (c[2] and cfg.in_scope(c[2]))]
    base_paths = {c[1] for c in ch if c[1] and cfg.in_scope(c[1])}
    head_paths = {c[2] for c in ch if c[2] and cfg.in_scope(c[2])}
    rb = analyze_ref(repo, base, cfg, base_paths)
    rh = analyze_ref(repo, head, cfg, head_paths)
    db = sum(r["debt"] for r in rb.values())
    dh = sum(r["debt"] for r in rh.values())

    failures = []
    if dh > db + EPS:
        failures.append(f"debt over touched files rose {db:.2f} -> {dh:.2f}")
    failures += new_errors(rb, rh, ch)
    failures += new_ignore_markers(repo, base, head, cfg, ch)
    counterpart = {c[2]: c[1] for c in ch if c[2]}
    smell_errors, smell_notes = new_file_smells(rb, rh, ch)
    failures += smell_errors
    failures += class_state_rises(rb, rh, ch)
    rows = []
    for path, f in new_brains(rb, rh, ch):
        bm = cfg.profile_for(path).brain_metric
        failures.append(f"{path}:{f['line']} {f['name']}: new brain function "
                        f"({bm} {f[bm]}, nloc {f['nloc']})")
    strict = cfg.diff.get("strict", False)
    for path, r in sorted(rh.items()):
        old = rb.get(counterpart.get(path) or "")
        old_sup = {(tuple(s["smells"]), s["reason"]) for s in (old["suppressions"] if old else [])}
        for s in r["suppressions"]:
            if not s["valid"]:
                failures.append(f"{path}:{s['line']}: invalid suppression (needs known smell and '-- reason')")
            elif (tuple(s["smells"]), s["reason"]) not in old_sup:
                sup = f"{path}:{s['line']} {','.join(s['smells'])} -- {s['reason']}"
                if strict:
                    failures.append(f"new suppression (strict) {sup}")
                else:
                    rows.append(f"  new suppression {sup}")
    for st, bp, hp in ch:
        d0 = rb[bp]["debt"] if bp in rb else 0.0
        d1 = rh[hp]["debt"] if hp in rh else 0.0
        if abs(d1 - d0) > EPS:
            name = hp if bp in (None, hp) else f"{bp} -> {hp}"
            rows.append(f"  {st} {name}: debt {d0:.1f} -> {d1:.1f}")
    lang = lambda p: cfg.profile_for(p).language  # noqa: E731
    shp, dfl, gone = flow.shape_compare(rb, rh, lang), flow.debt_flow(rb, rh, ch), flow.left_scope(rb, ch, cfg.in_scope)
    rows += flow.shape_rows(shp) + flow.debt_flow_row(dfl)
    rows += [f"  WARNING left scope: {g['from']} -> {g['to']} (debt {g['debt']:.1f})" for g in gone]
    cap = cfg.diff.get("max_relocated")
    if cap is not None and (dfl["relocated_share"] or 0) > cap + EPS:
        failures.append(f"relocated share {dfl['relocated_share']:.2f} > max_relocated {cap}")
    cc = flow.config_change(repo, base, head, cfg, analyze_ref)
    if cc:
        rows.append(flow.config_change_row(cc))
        failures += flow.strict_config_failures(cc) if strict else []
    zc = zones.compare(rb, rh, cfg.zones, ch) if cfg.zones else None
    rows += [f"  zone {z}: debt {x['debt_before']:.1f} -> {x['debt_after']:.1f}, new brains {x['new_brains']}"
             for z, x in (zc or {}).items()]
    arch = architecture.compare_refs(repo, base, head, cfg)   # None without [architecture]
    if arch:
        failures += arch[0]
        rows += [f"  {g}" for g in arch[1]]
        rows += [f"  WARNING {w}" for w in arch[2]]
    from . import docs as docsmod, docstrings  # noqa: PLC0415
    doc_res = docsmod.compare(repo, base, head, cfg)          # None without [docs]
    if doc_res:
        failures += doc_res.failures
        rows += [f"  WARNING {w}" for w in doc_res.warnings]
        rows += [f"  review {d} (references {t}, changed here)" for d, t in sorted(set(doc_res.review))[:20]]
        from . import docs_stale  # noqa: PLC0415
        touched = {p for _, bp, hp in gitio.changes(repo, base, head) for p in (bp, hp) if p}
        co = docs_stale.cochange_review(repo, cfg, touched, [x for x in gitio.ls_files(repo, head)
                                                             if docsmod.is_doc(x, cfg.docs)])
        reviewed = {d for d, _ in doc_res.review}
        co = [c for c in co if c[0] not in reviewed]
        rows += [f"  review {d} (changes with {f} in {n} commits, degree {g}; {f} changed here)"
                 for d, f, n, g in co[:10]]
        doc_res.notes.extend(f"co-change review: {d} with {f} ({n} shared, degree {g})" for d, f, n, g in co)
        from . import agent_docs  # noqa: PLC0415
        ren = {hp: bp for _, bp, hp in gitio.changes(repo, base, head) if bp and hp and bp != hp}
        over, dup = agent_docs.compare(agent_texts(repo, base, cfg.docs), agent_texts(repo, head, cfg.docs),
                                       ren, cfg.docs)
        if cfg.docs.get("agent_budget", "warn") == "fail":
            failures += over
        else:
            doc_res.warnings.extend(over)
            rows += [f"  WARNING {w}" for w in over]
        doc_res.warnings.extend(dup)
        rows += [f"  WARNING {w}" for w in dup]
    ds = docstrings.compare_refs(repo, base, head, cfg, gitio.changes(repo, base, head))
    failures += ds or []
    write_json(a.json, {"meta": meta(repo, cfg, base=base, head=head or "worktree"),
                        "debt_base": round(db, 3), "debt_head": round(dh, 3),
                        "failures": failures, "notes": smell_notes, "base": rb, "head": rh,
                        "shape": shp, "debt_flow": dfl, "left_scope": gone,
                        **({"config_change": cc} if cc else {}),
                        **({"architecture_improvements": arch[1]} if arch else {}),
                        **({"zones": zc} if zc is not None else {}),
                        **({"docs": {"warnings": doc_res.warnings, "notes": doc_res.notes,
                                     "review": sorted(set(doc_res.review))}} if doc_res else {})})
    print("\n".join(rows))
    for n in smell_notes:
        print(f"  NOTE {n}")
    for f in failures:
        print(f"  FAIL {f}")
    verdict = "FAIL" if failures else "PASS"
    print(f"DIFF {verdict} {repo.name} base={base[:10]} head={(head or 'worktree')[:10]} "
          f"profile={cfg.label()}: {len(ch)} touched files, debt {db:.2f} -> {dh:.2f}, "
          f"{len(failures)} failure(s)")
    return 1 if failures else 0


def cmd_arch(a) -> int:
    repo = Path(a.repo).resolve()
    ref = gitio.rev(repo, a.ref) if a.ref else None
    cfg = _load(a, repo, ref)
    if a.depth is not None:
        if a.depth < 1:
            raise ValueError("--depth must be >= 1")
        if cfg.architecture:
            cfg.architecture = {**cfg.architecture, "cycle_depth": a.depth}
    res = architecture.analyse(repo, ref, cfg)
    if res is None:
        raise ValueError(f"{cfg.source}: no [architecture] table")
    depth = cfg.architecture.get("cycle_depth", 2)
    edges = architecture.edge_counts(res, depth) if a.edges else None
    write_json(a.json, {"meta": meta(repo, cfg, ref=ref or "worktree", depth=depth),
                        **architecture.to_json(res),
                        **({"edges": [{"from": x, "to": y, "n": n} for x, y, n in edges]}
                           if edges is not None else {})})
    print("\n".join(architecture.report_lines(res)))
    if edges is not None:
        both = {(x, y) for x, y, _ in edges} & {(y, x) for x, y, _ in edges}
        print(f"  module edges between groups at depth {depth} (* = both directions):")
        for x, y, n in edges[:a.top]:
            print(f"    {n:5}  {x} -> {y}{'  *' if (x, y) in both else ''}")
    for w in res.warnings:
        print(f"  WARNING {w}")
    big = max((len(c["nodes"]) for c in res.cycles), default=0)
    print(f"ARCH {repo.name}@{(ref or 'worktree')[:10]}{' (trial)' if a.trial_config else ''}: "
          f"{res.files} files, {len(res.imports)} imports, "
          f"{len(res.violations)} violation(s), {len(res.cycles)} cycle(s) at depth {depth}"
          + (f" (largest {big} nodes, {sum(len(c['edges']) for c in res.cycles)} cycle edges)" if big else ""))
    return 0


def _docs_off(a, repo: Path, cfg, ref) -> int:
    """No [docs] table: docs health is opt-in, so say so and succeed (CI may call it everywhere)."""
    print(f"DOCS OFF {repo.name}: {cfg.source} has no [docs] table (docs health is opt-in, see "
          f"docs/DOCS_HEALTH.md); `codehealth docs --agent` works without it")
    write_json(a.json, {"meta": meta(repo, cfg, ref=ref or "worktree"), "off": True})
    return 0


def cmd_docs_stale(a, repo: Path, cfg) -> int:
    from . import docs_stale  # noqa: PLC0415
    if not cfg.docs:
        return _docs_off(a, repo, cfg, None)
    rows = docs_stale.stale_docs(repo, cfg, min_shared=a.min_shared, min_degree=a.min_degree)
    write_json(a.json, {"meta": meta(repo, cfg, ref="worktree", min_shared=a.min_shared,
                                     min_degree=a.min_degree), "stale": rows})
    print(f"{'doc':56} {'ref commits':>11} {'co-change':>9}  most changed")
    for r in rows[:a.top]:
        top = list(r["referenced"].items())[:2] + [(f, v["commits_since"]) for f, v in list(r["cochange"].items())[:1]]
        co = sum(v["commits_since"] for v in r["cochange"].values())
        print(f"{r['doc'][-56:]:56} {r['referenced_commits_since']:11} {co:9}  "
              + ", ".join(f"{f} ({n})" for f, n in top))
    print(f"DOCS-STALE {repo.name}: {len(rows)} living doc(s) whose referenced or co-changing files "
          f"changed after the doc's last commit")
    return 0


def agent_texts(repo: Path, ref: str | None, d: dict) -> dict[str, str]:
    from . import agent_docs  # noqa: PLC0415
    return gitio.read_files(repo, ref, [p for p in gitio.ls_files(repo, ref) if agent_docs.is_agent(p, d)])


def cmd_docs_agent(a, repo: Path, ref: str | None, cfg) -> int:
    from . import agent_docs, docs as docsmod  # noqa: PLC0415
    d = cfg.docs or {}                       # without a [docs] table: the default agent globs and budget
    probs = docsmod.check_config(d) if d else []
    if probs:
        raise ValueError(f"{cfg.source}: " + "; ".join(probs))
    rep = agent_docs.report(agent_texts(repo, ref, d), d)
    write_json(a.json, {"meta": meta(repo, cfg, ref=ref or "worktree"), **rep})
    print(f"{'agent doc':60} {'words':>6} {'lines':>6} {'over':>6}")
    for x in rep["docs"][:a.top]:
        print(f"{x['path'][-60:]:60} {x['words']:6} {x['lines']:6} {x['over'] or '':>6}")
    for x in rep["duplicates"][:10]:
        print(f"  repeated ({x['words']} words) in {', '.join(x['docs'])}: \"{x['start'][:60]}...\"")
    n_over = sum(1 for x in rep["docs"] if x["over"])
    print(f"DOCS-AGENT {repo.name}@{(ref or 'worktree')[:10]}: {len(rep['docs'])} agent docs, "
          f"{rep['total_words']} words, {n_over} over the budget of {rep['budget']}, "
          f"{len(rep['duplicates'])} repeated paragraph(s)")
    return 0


def cmd_docs(a) -> int:
    from . import docs as docsmod  # noqa: PLC0415
    repo = Path(a.repo).resolve()
    ref = gitio.rev(repo, a.ref) if a.ref else None
    cfg = _load(a, repo, ref)
    if a.stale:
        if ref:
            raise ValueError("--stale works on the working tree and full history (no --ref)")
        return cmd_docs_stale(a, repo, cfg)
    if a.agent:
        return cmd_docs_agent(a, repo, ref, cfg)
    res = docsmod.analyse(repo, ref, cfg)
    if res is None:
        return _docs_off(a, repo, cfg, ref)
    d = cfg.docs
    st = docsmod.stats(res, d)
    res.tree.close()
    broken = [(doc, o) for doc, occs in res.docs.items() if not docsmod.is_record(doc, d)
              for o in occs if o.status == "broken"]
    if a.stats:
        for (rec, kind, status, why), n in sorted(st.items()):
            print(f"  {rec:6} {kind:6} {status:6} {why:24} {n}")
    for doc, o in broken[:a.top]:
        print(f"  {doc}:{o.line}{f' ({o.where})' if o.where else ''} {o.ref.kind} `{o.ref.text}`: {o.reason}")
    write_json(a.json, {"meta": meta(repo, cfg, ref=ref or "worktree"),
                        "stats": [{"docs": k[0], "kind": k[1], "status": k[2], "reason": k[3], "n": n}
                                  for k, n in sorted(st.items())],
                        "broken": [{"doc": doc, "line": o.line, "where": o.where, "kind": o.ref.kind,
                                    "text": o.ref.text, "reason": o.reason} for doc, o in broken]})
    refs = sum(st.values())
    print(f"DOCS {repo.name}@{(ref or 'worktree')[:10]}: {len(res.docs)} docs, {refs} references, "
          f"{sum(n for k, n in st.items() if k[2] == 'ok')} ok, {len(broken)} broken in living docs, "
          f"{sum(n for k, n in st.items() if k[2] == 'broken' and k[0] == 'record')} in records")
    return 0


def cmd_hotspots(a) -> int:
    repo = Path(a.repo).resolve()
    cfg = _load(a, repo, None)
    reports = analyze_ref(repo, None, cfg)
    counts = gitio.commit_counts(repo, a.since)
    rows = sorted(({"path": p, "commits": counts.get(p, 0), "debt": r["debt"],
                    "health": r["health"], "nloc": r["nloc"],
                    "rank": counts.get(p, 0) * r["debt"],
                    "max_lcom4": r["max_lcom4"]} for p, r in reports.items()),
                  key=lambda x: -x["rank"])
    write_json(a.json, {"meta": meta(repo, cfg, since=a.since), "hotspots": rows})
    print(f"{'file':60} {'commits':>7} {'debt':>8} {'health':>6} {'rank':>9} {'lcom4':>5}")
    for x in rows[:a.top]:
        lc = "-" if x["max_lcom4"] is None else x["max_lcom4"]
        print(f"{x['path'][-60:]:60} {x['commits']:7} {x['debt']:8.1f} {x['health']:6.1f} {x['rank']:9.0f} {lc:>5}")
    print(f"HOTSPOTS {repo.name}: {len(rows)} files ranked by commits x debt"
          + (f" since {a.since}" if a.since else ""))
    return 0


def cmd_coupling(a) -> int:
    repo = Path(a.repo).resolve()
    cfg = _load(a, repo, None)
    keep = {p for p in gitio.ls_files(repo, None) if cfg.in_scope(p)}
    commits, skipped = coupling.commit_file_sets(repo, a.since, a.max_files_per_commit, keep.__contains__)
    res = coupling.compute(commits, a.depth, a.min_shared, a.min_degree, a.include_test_pairs)
    write_json(a.json, {"meta": meta(repo, cfg, since=a.since, max_files_per_commit=a.max_files_per_commit,
                                     min_shared=a.min_shared, min_degree=a.min_degree, depth=a.depth,
                                     include_test_pairs=a.include_test_pairs,
                                     commits=len(commits), skipped_commits=skipped), **res})
    print(f"{'file a':45} {'file b':45} {'shared':>6} {'degree':>6}")
    for x in res["pairs"][:a.top]:
        print(f"{x['a'][-45:]:45} {x['b'][-45:]:45} {x['shared']:6} {x['degree']:6.2f}"
              + ("  cross-module" if x["cross_module"] else ""))
    if res["module_pairs"]:
        print(f"\n{'module a':45} {'module b':45} {'shared':>6}")
        for x in res["module_pairs"][:a.top]:
            print(f"{x['a'][-45:]:45} {x['b'][-45:]:45} {x['shared']:6}")
    print(f"COUPLING {repo.name}: {len(res['pairs'])} file pairs over thresholds, "
          f"{len(res['module_pairs'])} cross-module pairs, {len(commits)} commits used, {skipped} skipped (large)")
    return 0


def cmd_self_test(a, repo: Path, log: Path) -> int:
    base = gitio.rev(repo, "HEAD")
    cfg = (config.parse(Path(a.config).read_text(), f"override:{a.config}") if a.config
           else config.load(repo, base))
    ref_base = gitio.merge_base(repo, a.ref_base, "HEAD") if a.ref_base else None
    ok, checks, what = gatemod.self_test(repo, cfg, log, a.mutate, ref_base)
    write_json(a.json, {"meta": {"tool": "cce-code-health", "version": __version__, "self_test": True,
                                 "mutation": what, "ref_base": ref_base, "log": str(log)},
                        "checks": [c.__dict__ for c in checks]})
    print(f"  mutation: {what}")
    for c in checks:
        label = ("detected" if c.outcome == "detected" else
                 "BASELINE" if "without mutation" in c.detail else
                 "ERROR   " if c.outcome == "error" else "MISSED  ")
        print(f"  {label} {c.name:12} {c.seconds:7.1f} s  {c.detail}")
    kind = gatemod.self_test_kind(cfg)
    print(f"SELF-TEST {'PASS' if ok else 'FAIL'} {repo.name}: "
          f"{sum(c.ok for c in checks)}/{len(checks)} {kind} tiers detected the mutation (log {log})"
          if what != "none (baseline failed)" else
          f"SELF-TEST FAIL {repo.name}: {len(checks)} tier(s) fail without mutation (log {log})")
    return 0 if ok else 1


def _resolves(repo: Path, ref: str) -> bool:
    try:
        gitio.rev(repo, ref)
        return True
    except gitio.GitError:
        return False


def _gate_override(repo: Path, base_ref: str, path: str | None) -> Path | None:
    """The --config file as an override, or None when it is byte-identical to the config committed
    at the gate's base (then the gate is exactly the committed one, not a trial)."""
    if not path:
        return None
    p = Path(path).resolve()
    try:
        committed = gitio.git(repo, "cat-file", "blob",
                              f"{gitio.merge_base(repo, base_ref, 'HEAD')}:{config.CONFIG_PATH}")
    except gitio.GitError:
        return p
    if committed != p.read_bytes():
        return p
    print(f"  note: --config {path} is identical to the base's committed config: not a trial")
    return None


def cmd_gate(a) -> int:
    repo = Path(a.repo).resolve()
    log = Path(a.log) if a.log else Path(tempfile.gettempdir()) / f"codehealth-gate-{repo.name}.log"
    if a.self_test:
        return cmd_self_test(a, repo, log)
    revert = a.revert or []
    if revert and a.require_gain:
        raise ValueError("--revert and --require-gain are incompatible: a revert raises debt")
    head_tree = gitio.worktree_tree(repo)
    head = (gitio.rev(repo, "HEAD")
            if head_tree == gitio.git(repo, "rev-parse", "HEAD^{tree}").decode().strip() else "worktree")
    info: dict = {}
    override = _gate_override(repo, a.base, a.config)
    checks, base, ref_base = gatemod.gate(repo, a.base, a.cadence, log,
                                          override, a.mode,
                                          a.ref_base, require_gain=a.require_gain, info=info,
                                          revert=revert, head_tree=head_tree, plan=a.plan,
                                          behaviour_only=a.behaviour_only)
    if revert:
        revert = [gitio.rev(repo, s) for s in revert if _resolves(repo, s)]
    write_json(a.json, {"meta": {"tool": "cce-code-health", "version": __version__, "backends": backends(),
                                 "base": base,
                                 "ref_base": ref_base, "head": head, "revert": revert, "cadence": a.cadence, "mode": a.mode,
                                 "log": str(log), **info, "require_gain": a.require_gain,
                                 "trial": override is not None, "behaviour_only": a.behaviour_only,
                                 "head_tree": head_tree},
                        "checks": [c.__dict__ for c in checks]})
    for c in checks:
        detail = c.detail if len(c.detail) <= DETAIL_CHARS else (
            c.detail[:DETAIL_CHARS] + f" ... ({len(c.detail)} chars{'; full detail in --json' if not a.json else ''})")
        print(f"  {'ok  ' if c.ok else 'FAIL'} {c.name:12} {c.seconds:7.1f} s  {detail}")
    failed = [c.name for c in checks if not c.ok]
    verdict = "FAIL" if failed else "TRIAL" if override else "PASS"
    print(f"GATE {verdict} {repo.name} base={base[:10]} ref-base={ref_base[:10]} "
          f"head={head[:10]} mode={a.mode}{' (behaviour only)' if a.behaviour_only else ''} cadence={a.cadence} "
          f"debt={info['debt_before']}->{info['debt_after']}"
          + (f" revert={len(revert)}" if revert else "")
          + f": {len(checks) - len(failed)}/{len(checks)} checks passed"
          + (f", failed: {', '.join(failed)}" if failed else "")
          + (" [TRIAL: config override, not valid as CI evidence]" if override else "") + f" (log {log})")
    return 1 if failed else 3 if override else 0


DETAIL_CHARS = 600   # console line per check; the gate JSON keeps the full detail
RESULTS = ("accepted", "accepted-neutral", "gate-fail", "no-gain", "review-reject")
KEPT = ("accepted", "accepted-neutral")   # results whose commit stays: must be committed


def _gained(m: dict) -> bool:
    """A gain for `accepted`: optimize and interface steps always (judged by their tiers and
    plan); otherwise a debt drop, or in restructure mode debt not rising while the size-smell
    weight drops (a file split)."""
    if m["mode"] in ("optimize", "interface") or m["debt_after"] < m["debt_before"] - EPS:
        return True
    sz = m.get("size_smells")
    return (m["mode"] == "restructure" and m["debt_after"] <= m["debt_before"] + EPS
            and isinstance(sz, list) and len(sz) == 2 and sz[1] < sz[0])


def _infer_result(checks: list, m: dict) -> str:
    if any(not c["ok"] for c in checks):
        return "gate-fail"
    return "accepted" if _gained(m) else "no-gain"


def _check_log_args(a, data: dict) -> tuple[list, dict, str]:
    """Validate the gate JSON and the arguments; returns (checks, meta, result)."""
    meta_ = data.get("meta", {})
    if meta_.get("self_test") or "checks" not in data:
        raise ValueError("--gate-json is a self-test or not a gate JSON; log needs `codehealth gate --json`")
    if meta_.get("trial"):
        raise ValueError("--gate-json is a trial gate (--config): not valid evidence, refusing")
    if meta_.get("behaviour_only"):
        raise ValueError("--gate-json is a --behaviour-only merge-check, not a step: refusing")
    for k in ("base", "ref_base", "mode", "head_tree", "debt_before", "debt_after"):
        if k not in meta_:
            raise ValueError(f"--gate-json meta lacks {k!r} (written by an older codehealth?)")
    if not re.fullmatch(r"[A-Za-z0-9._-]+", a.campaign):
        raise ValueError(f"--campaign must match [A-Za-z0-9._-]+, got {a.campaign!r}")
    reverting = bool(meta_.get("revert"))
    if reverting:
        if a.result not in (None, "gate-fail", "review-reject"):
            raise ValueError(f"--result {a.result} is not allowed for a revert gate JSON "
                             "(gate-fail or review-reject)")
        if not a.reason:
            raise ValueError("a revert gate JSON needs --reason")
    else:
        if a.result in ("review-reject", "accepted-neutral") and not a.reason:
            raise ValueError(f"--result {a.result} needs --reason")
    checks = data["checks"]
    failed = [c for c in checks if not c["ok"]]
    gained = _gained(meta_)
    if reverting:
        result = a.result or ("gate-fail" if failed else "review-reject")
    else:
        result = a.result or _infer_result(checks, meta_)
    if getattr(a, "rerun_of", None) is not None and not a.reason:
        raise ValueError("--rerun-of needs --reason (why the earlier gate failed without the step being at fault)")
    if (not reverting and a.reason and getattr(a, "rerun_of", None) is None
            and result not in ("review-reject", "accepted-neutral", "gate-fail")):
        raise ValueError(f"--reason is only for review-reject, accepted-neutral or gate-fail (result: {result})")
    ext = getattr(a, "external_fail", None)
    if ext is not None:
        if not re.fullmatch(r"[A-Za-z0-9._-]+", ext):
            raise ValueError(f"--external-fail must match [A-Za-z0-9._-]+, got {ext!r}")
        if result != "gate-fail" or reverting or not a.reason:
            raise ValueError("--external-fail needs --result gate-fail and --reason (what the external check "
                             "reported), and is not for revert gate JSONs")
        if failed:
            raise ValueError(f"--external-fail: check {failed[0]['name']} already failed in the gate JSON; "
                             "log that failure instead")
    elif result == "gate-fail" and not failed:
        raise ValueError("--result gate-fail but every check in the gate JSON passed (a check run outside "
                         "codehealth that failed: --external-fail NAME --reason ...)")
    if result != "gate-fail" and failed:
        raise ValueError(f"--result {result} but check {failed[0]['name']} failed in the gate JSON")
    if result == "accepted" and not gained:
        raise ValueError(f"--result accepted but debt did not drop ({meta_['debt_before']} -> {meta_['debt_after']}"
                         + (f", size smells {meta_['size_smells'][0]} -> {meta_['size_smells'][1]}"
                            if meta_["mode"] == "restructure" and meta_.get("size_smells") else "") + "); "
                         "a deliberate step without gain (gated without --require-gain) is accepted-neutral")
    if result == "accepted-neutral":
        if meta_["mode"] in ("optimize", "interface"):
            raise ValueError(f"--result accepted-neutral is for refactor and restructure; {meta_['mode']} uses accepted")
        if meta_.get("require_gain") or any(c["name"] == "gain" for c in checks):
            raise ValueError("--result accepted-neutral needs a gate run without --require-gain")
        if meta_["debt_after"] > meta_["debt_before"] + EPS:
            raise ValueError(f"--result accepted-neutral but debt rose ({meta_['debt_before']} -> {meta_['debt_after']})")
    return checks, meta_, result


def _logged_commit(repo: Path, head: str | None, m: dict) -> str:
    """The commit that carries the judged tree: HEAD, or --head SHA (an ancestor of HEAD, for late logging)."""
    name = head or "HEAD"
    sha = gitio.rev(repo, name)
    tree = gitio.git(repo, "rev-parse", f"{sha}^{{tree}}").decode().strip()
    if tree != m["head_tree"]:
        hint = "" if head else "; commit the gated change first, or name the step commit with --head SHA"
        raise ValueError(f"{name}'s tree differs from the tree the gate judged "
                         f"({name} {tree[:10]}, gate {m['head_tree'][:10]}){hint}")
    if head:
        try:
            gitio.git(repo, "merge-base", "--is-ancestor", sha, "HEAD")
        except gitio.GitError:
            raise ValueError(f"--head {head} is not an ancestor of HEAD: the step is not on this branch") from None
    return sha


def target_debt(target: str, fd: dict | None, renames: dict[str, str] | None = None) -> dict | None:
    """The function target's own debt before and after, and the new functions with debt in its
    file (an extracted helper that is itself a hotspot), from the gate's `function_debt`.
    None when the gate JSON has no function data or the target names no function. A target
    `path::name` matches `path::name` exactly, else a function whose name ends in `::name` or
    `.name` (C++ namespaces, Python classes). `relocated`: the new functions' debt as a share
    of the target's drop (near 1: the complexity moved to a new address), None without a drop."""
    if not fd or "::" not in target:
        return None
    path, name = target.split("::", 1)
    before, after = fd.get("before", {}), fd.get("after", {})

    def pick(table):
        if f"{path}::{name}" in table:
            return [f"{path}::{name}"]
        return [q for q in table if q.startswith(f"{path}::") and
                (q.endswith(f"::{name}") or q.endswith(f".{name}"))]
    kb, ka = pick(before), pick(after)
    if len(kb) > 1 or len(ka) > 1:
        return {"ambiguous": sorted(set(kb + ka))}
    new = {q[len(path) + 2:]: d for q, d in after.items()
           if q.startswith(f"{path}::") and q not in before and q not in ka}
    b, af = before[kb[0]] if kb else 0.0, after[ka[0]] if ka else 0.0
    drop = b - af
    return {"before": b, "after": af, "new_in_file": dict(sorted(new.items(), key=lambda x: -x[1])),
            "relocated": round(min(sum(new.values()) / drop, 9.99), 2) if drop > EPS else None}


def _branch(repo: Path) -> str | None:
    """The worktree's branch (None when detached)."""
    try:
        return gitio.git(repo, "symbolic-ref", "--short", "-q", "HEAD").decode().strip() or None
    except gitio.GitError:
        return None


def cmd_log(a) -> int:
    repo = Path(a.repo).resolve()
    gj = Path(a.gate_json).resolve()
    data = json.loads(gj.read_text())
    checks, m, result = _check_log_args(a, data)
    reverts = list(m.get("revert") or [])
    head_sha = m.get("head") if re.fullmatch(r"[0-9a-f]{40}", str(m.get("head"))) else None
    if result in KEPT or (reverts and result == "review-reject"):
        head_sha = _logged_commit(repo, a.head, m)
        tree = gitio.git(repo, "rev-parse", f"{head_sha}^{{tree}}").decode().strip()
        if result in KEPT and tree == gitio.git(repo, "rev-parse", f"{m['base']}^{{tree}}").decode().strip():
            raise ValueError(f"{a.head or 'HEAD'}'s tree equals the base's tree: nothing was committed")
    elif a.head:
        raise ValueError(f"--head is only for kept results ({', '.join(KEPT)}) and committed reverts")
    out = (Path(a.out) if a.out else gatemod._common_dir(repo) / "runs" / f"{a.campaign}.jsonl").resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    # one log per clone, shared by all its worktrees: engineers on parallel branches append to the
    # same file, so the read-number-append below holds an exclusive lock
    with open(out.with_name(out.name + ".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        return _append_log(a, repo, out, gj, checks, m, result, reverts, head_sha)


def _gj_path(gj: Path, repo: Path) -> str:
    """The gate JSON path as logged: relative to the repo root when inside it (run logs get
    copied into public repos), else absolute."""
    try:
        return str(gj.relative_to(repo))
    except ValueError:
        return str(gj)


def _check_rerun(a, same: list[dict], gj: Path, repo: Path) -> dict:
    """Records already logged for this campaign, tree and base must all be gate-fails, and
    --rerun-of must name the last of them; returns the fields the re-run record adds."""
    rerun_of = getattr(a, "rerun_of", None)
    if not same:
        if rerun_of is not None:
            raise ValueError(f"--rerun-of {rerun_of}: campaign {a.campaign} has no step for this tree and base")
        return {}
    last = same[-1]
    if rerun_of is None:
        hint = (f"; a re-run of a failed gate on the same tree is logged with --rerun-of {last.get('step')} "
                f"--reason ..." if all(r.get("result") == "gate-fail" for r in same) else "")
        raise ValueError(f"duplicate: campaign {a.campaign} already has step {last.get('step')} "
                         f"for this tree and base{hint}")
    if any(r.get("result") != "gate-fail" for r in same):
        kept = next(r for r in same if r.get("result") != "gate-fail")
        raise ValueError(f"--rerun-of: step {kept.get('step')} for this tree and base is {kept.get('result')}, "
                         "only gate-fails can be re-run")
    if rerun_of != last.get("step"):
        raise ValueError(f"--rerun-of {rerun_of}: the last step for this tree and base is {last.get('step')}")
    if any(_gj_path(gj, repo) == r.get("gate_json") or str(gj) == r.get("gate_json") for r in same):
        raise ValueError("--rerun-of: this gate JSON is already logged; a re-run needs a new gate run")
    return {"rerun_of": rerun_of, "prior_gate_json": [r.get("gate_json") for r in same]}


def _append_log(a, repo, out, gj, checks, m, result, reverts, head_sha) -> int:
    lines = [ln for ln in out.read_text().splitlines() if ln.strip()] if out.is_file() else []
    same = [r for r in map(json.loads, lines)
            if (r.get("campaign"), r.get("head_tree"), r.get("base_sha")) == (a.campaign, m["head_tree"], m["base"])]
    rerun = _check_rerun(a, same, gj, repo)
    failed = next((c["name"] for c in checks if not c["ok"]), None)
    ext = getattr(a, "external_fail", None)
    if ext:
        failed = f"external:{ext}"
    rec = {"campaign": a.campaign, "step": len(lines) + 1, "class": "revert" if reverts else m["mode"], "target": a.target,
           "recipe": a.recipe, "result": result, "failed_tier": failed, "reason": a.reason,
           "debt_before": m["debt_before"], "debt_after": m["debt_after"], "base_sha": m["base"],
           "ref_base_sha": m["ref_base"], "head_sha": head_sha, "head_tree": m["head_tree"],
           "tool_version": m.get("version"), "logged_with": __version__, "model": a.model,
           "target_debt": target_debt(a.target, m.get("function_debt")),
           "hypothesis": a.hypothesis, "reverts": reverts, "checks": {c["name"]: c["ok"] for c in checks},
           "details": {c["name"]: c.get("detail", "") for c in checks},
           "gate_json": _gj_path(gj, repo), "branch": _branch(repo), **rerun,
           "time": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    with open(out, "a") as f:
        f.write(json.dumps(rec) + "\n")
    td = rec["target_debt"] or {}
    rel = f", {td['relocated']:.0%} of it relocated" if td.get("relocated") else ""
    fn = (f", function {td['before']} -> {td['after']}{rel}" if "before" in td else
          f", function ambiguous: {', '.join(td['ambiguous'])}" if "ambiguous" in td else "")
    born = ", ".join(f"{k} {v}" for k, v in list(td.get("new_in_file", {}).items())[:3])
    print(f"LOG {a.campaign} step {rec['step']} {result} {a.target} "
          f"debt {m['debt_before']} -> {m['debt_after']}{fn}"
          + (f", new in file: {born}" if born else "") + f" ({out})")
    return 0


def cmd_stats(a) -> int:
    from . import stats as statsmod  # noqa: PLC0415
    repo = Path(a.repo).resolve()
    paths = [Path(x) for x in a.runs] if a.runs else [gatemod._common_dir(repo) / "runs", repo / ".codehealth" / "runs"]
    recs, warnings = statsmod.read_logs(paths)
    if a.campaign:
        recs = [r for r in recs if r.get("campaign") in a.campaign]
    st = statsmod.recipe_stats(recs)
    write_json(a.json, {"meta": {"tool": "cce-code-health", "version": __version__, "sources": [str(p) for p in paths],
                                 "campaigns": sorted({str(r.get("campaign")) for r in recs}), "records": len(recs)},
                        "recipes": st, "warnings": warnings})
    print("\n".join(statsmod.table(st)))
    for w in warnings[:10]:
        print(f"  WARNING {w}")
    camps = sorted({str(r.get("campaign")) for r in recs})
    print(f"STATS {repo.name}: {len(recs)} records, {len(st)} recipes, campaigns {', '.join(camps) or '-'}")
    return 0


def cmd_config(a) -> int:
    repo = Path(a.repo).resolve()
    if not a.check:
        print("codehealth: error: config needs --check", file=sys.stderr)
        return 2
    path = Path(a.config) if a.config else repo / config.CONFIG_PATH
    if not path.is_file():
        print(f"CONFIG FAIL {path}: no such file")
        return 1
    info, problems = config.check(path.read_text())
    for line in info:
        print(f"  {line}")
    for p in problems:
        print(f"  PROBLEM {p}")
    print(f"CONFIG {'FAIL' if problems else 'OK'} {path}: {len(problems)} problem(s)")
    return 1 if problems else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="codehealth", description=__doc__)
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn, help_ in (("scan", cmd_scan, "score every in-scope file"),
                            ("diff", cmd_diff, "ratchet: compare merge-base and head"),
                            ("hotspots", cmd_hotspots, "rank files by commits x debt"),
                            ("arch", cmd_arch, "architecture rules: layers, forbidden imports, cycles"),
                            ("gate", cmd_gate, "behaviour gate: static rules and tiers, base vs worktree")):
        p = sub.add_parser(name, help=help_)
        p.set_defaults(fn=fn)
        p.add_argument("--repo", default=".")
        p.add_argument("--json", type=_json_out, help="write the full report to this file")
        if name in ("scan", "hotspots", "arch"):
            p.add_argument("--top", type=int, default=20 if name != "arch" else 50)
            p.add_argument("--config", dest="trial_config",
                           help="read-only trial: use this config file instead of the repo's")
    pk = sub.add_parser("coupling", help="change coupling: files that change together in history")
    pk.set_defaults(fn=cmd_coupling)
    pk.add_argument("--repo", default=".")
    pk.add_argument("--json", type=_json_out, help="write the full report to this file")
    pk.add_argument("--since", help="only use commits since this date")
    pk.add_argument("--max-files-per-commit", type=int, default=30, help="skip larger commits (default 30)")
    pk.add_argument("--min-shared", type=int, default=5, help="min shared commits (default 5)")
    pk.add_argument("--min-degree", type=float, default=0.5, help="min coupling degree (default 0.5)")
    pk.add_argument("--config", dest="trial_config",
                    help="read-only trial: use this config file instead of the repo's")
    pk.add_argument("--include-test-pairs", action="store_true",
                    help="keep pairs of a test file with a non-test file (dropped by default)")
    pk.add_argument("--depth", type=int, help="module = first N directory components (default: whole directory)")
    pk.add_argument("--top", type=int, default=30)
    pd = sub.add_parser("docs", help="documentation references: broken paths, anchors, test ids, Python names")
    pd.set_defaults(fn=cmd_docs)
    pd.add_argument("--repo", default=".")
    pd.add_argument("--json", type=_json_out, help="write the full report to this file")
    pd.add_argument("--ref", help="commit to analyse (default: working tree)")
    pd.add_argument("--stats", action="store_true", help="counts per docs class, kind, status and reason")
    pd.add_argument("--top", type=int, default=30, help="broken references (or --stale docs) to list")
    pd.add_argument("--stale", action="store_true",
                    help="rank living docs by commits to their referenced and co-changing files since the "
                         "doc's last change")
    pd.add_argument("--agent", action="store_true",
                    help="agent docs (CLAUDE.md, .claude/...): words per doc against the budget, repeated paragraphs")
    pd.add_argument("--min-shared", type=int, default=3, help="--stale co-change: min shared commits (default 3)")
    pd.add_argument("--min-degree", type=float, default=0.5, help="--stale co-change: min degree (default 0.5)")
    pd.add_argument("--config", dest="trial_config",
                    help="read-only trial: use this config file instead of the repo's")
    pc = sub.add_parser("config", help="validate the gate configuration")
    pc.set_defaults(fn=cmd_config)
    pc.add_argument("--repo", default=".")
    pc.add_argument("--json", type=_json_out, help=argparse.SUPPRESS)
    pc.add_argument("--check", action="store_true", help="validate .codehealth/config.toml")
    pc.add_argument("--config", help="validate this file instead of the working tree's config")
    ph = sub.add_parser("hook", help="Claude Code PostToolUse hook: per-file debt feedback from stdin JSON")
    ph.set_defaults(fn=cmd_hook)
    ph.add_argument("--base", default="HEAD", help="ref to compare the edited file against (default HEAD)")
    pst = sub.add_parser("stats", help="playbook statistics per recipe from campaign run logs")
    pst.set_defaults(fn=cmd_stats)
    pst.add_argument("--repo", default=".")
    pst.add_argument("--json", type=_json_out, help="write the full report to this file")
    pst.add_argument("--runs", nargs="+", help="run-log files or directories (default: the live log under "
                     "<git-common-dir>/codehealth/runs and .codehealth/runs)")
    pst.add_argument("--campaign", nargs="+", help="only these campaigns")
    pl = sub.add_parser("log", help="append one validated line to a campaign run log")
    pl.set_defaults(fn=cmd_log)
    pl.add_argument("--repo", default=".")
    pl.add_argument("--gate-json", required=True, help="output of `codehealth gate --json`")
    pl.add_argument("--campaign", required=True, help="campaign id [A-Za-z0-9._-]+")
    pl.add_argument("--target", required=True, help="path::qualname")
    pl.add_argument("--recipe", required=True)
    pl.add_argument("--result", choices=RESULTS, help="default: inferred from the gate JSON")
    pl.add_argument("--reason", help="required for --result review-reject, accepted-neutral and revert gate JSONs")
    pl.add_argument("--head", help="the commit that carries the judged tree (default HEAD); must be an "
                    "ancestor of HEAD, for logging after later commits")
    pl.add_argument("--rerun-of", type=int, metavar="STEP",
                    help="log a new gate run of a tree already logged as gate-fail (step STEP, the last "
                         "for this tree and base), e.g. after a flaky tier; needs --reason; the record "
                         "carries rerun_of and prior_gate_json")
    pl.add_argument("--external-fail", metavar="NAME",
                    help="record a gate-fail of a check run outside codehealth (e.g. a GPU or SASS check) "
                         "on a gate JSON whose checks all passed; needs --result gate-fail and --reason; "
                         "failed_tier becomes external:NAME")
    pl.add_argument("--model")
    pl.add_argument("--hypothesis")
    pl.add_argument("--out", help="default: <git-common-dir>/codehealth/runs/<campaign>.jsonl")
    sub.choices["scan"].add_argument("--ref", help="commit to scan (default: working tree)")
    sub.choices["arch"].add_argument("--ref", help="commit to analyse (default: working tree)")
    sub.choices["arch"].add_argument("--depth", type=int,
                                     help="group modules by this many dotted components for cycles and "
                                          "--edges (overrides cycle_depth; a large value = module level)")
    sub.choices["arch"].add_argument("--edges", action="store_true",
                                     help="also list the counts of module edges between groups at the depth")
    sub.choices["scan"].add_argument("--group-depth", type=int,
                                     help="also aggregate debt, NLOC and health per directory prefix of this "
                                          "many path components")
    sub.choices["diff"].add_argument("--base", default="HEAD",
                                     help="base ref; its merge-base with head is used (default HEAD)")
    sub.choices["diff"].add_argument("--head", help="head ref (default: working tree)")
    sub.choices["hotspots"].add_argument("--since", help="only count commits since this date")
    sub.choices["gate"].add_argument("--base", default="HEAD", help="base ref (merge-base is used; default HEAD). Ignored with "
                                     "--self-test, which mutates HEAD")
    sub.choices["gate"].add_argument("--ref-base", help="campaign base for reference and benchmark tiers "
                                     "(merge-base is used; default: same as --base); also exposed "
                                     "to tier commands as {ref_base}")
    sub.choices["gate"].add_argument("--mode", choices=("refactor", "optimize", "restructure", "interface"),
                                     default="refactor",
                                     help="refactor: bitwise, no slowdown; optimize: declared tolerance, speedup; "
                                     "restructure: refactor plus new modules under --plan; interface: "
                                     "refactor plus exactly the public-API changes the --plan lists")
    sub.choices["gate"].add_argument("--plan", help="restructure or interface mode: approved plan under "
                                     ".codehealth/restructure/ or .codehealth/interface/, read from the base commit")
    sub.choices["gate"].add_argument("--cadence", choices=("step", "campaign"), default="step")
    sub.choices["gate"].add_argument("--log", help="full log of tier commands")
    sub.choices["gate"].add_argument("--config", help="trial only: use this config instead of the base's")
    sub.choices["gate"].add_argument("--self-test", action="store_true",
                                     help="mutate one literal in a temporary HEAD worktree; every reference tier must detect it")
    sub.choices["gate"].add_argument("--mutate", help="with --self-test: mutate the literal at path:line "
                                     "or path:line:N (N-th numeric literal on the line, 1-based)")
    sub.choices["gate"].add_argument("--revert", action="append", metavar="SHA",
                                     help="gate a commit that exactly undoes this earlier accepted step "
                                     "(repeatable); debt may rise; incompatible with --require-gain")
    sub.choices["gate"].add_argument("--behaviour-only", action="store_true",
                                     help="merge-check of a lane whose steps were each gated: tiers only, "
                                     "no static checks, debt reported but not gated; not loggable")
    sub.choices["gate"].add_argument("--require-gain", action="store_true",
                                     help="add a static check `gain`: debt over touched files must drop")
    a = ap.parse_args(argv)
    _NOTED.clear()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            return a.fn(a)
    except (gitio.GitError, ValueError, OSError, RuntimeError, KeyError) as exc:
        print(f"codehealth: error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
