"""Profile cpp@2: params knee and density headline (docs/cpp2/design.md)."""
import json
import math

import pytest

pytest.importorskip("lizard")

from cce_code_health import config  # noqa: E402
from cce_code_health.cli import main  # noqa: E402
from cce_code_health.cpp_backend import analyze  # noqa: E402
from cce_code_health.profiles import get  # noqa: E402
from cce_code_health.report import function_debt  # noqa: E402

from test_git import commit, git  # noqa: E402

K = f"[[{config.ZONES_KEY}]]"
H = f"[{config.HEADLINE_KEY}]"


def params_fn(n, name="f", body="return 0;"):
    args = ", ".join(f"int a{i}" for i in range(n))
    return f"int {name}({args}) {{ {body} }}\n"


def debt(src, profile):
    fm = analyze("t.cpp", src, get(profile))
    return {f.name: function_debt(f, get(profile))[0] for f in fm.functions}


def test_params_knee_values():
    for n, want2, want1 in ((5, 0, 0), (8, 3.0, 3), (10, 5.0, 5), (11, 5.25, 6), (20, 7.5, 15)):
        assert debt(params_fn(n), "cpp@2") == {"f": want2}, n
        assert debt(params_fn(n), "cpp@1") == {"f": want1}, n


def test_knee_slope_changes_beyond_five():
    d = lambda n: debt(params_fn(n), "cpp@2")["f"]   # noqa: E731
    assert d(11) - d(10) == 0.25 and d(8) - d(7) == 1.0


def test_launcher_below_complex_function():
    launcher = debt(params_fn(20), "cpp@2")["f"]
    ifs = "".join(f"if (a > {i}) {{ a += {i}; }} " for i in range(24))
    complex_ = debt(params_fn(5, "g", ifs.replace("a >", "a0 >").replace("a +=", "a0 +=") + "return a0;"), "cpp@2")
    # CCN 25 (15 over the threshold), five params: debt 15.0
    assert launcher == 7.5 < complex_["g"]


def test_frozen_profiles_carry_no_knee():
    for name in ("python@0", "python@1", "cpp@0", "cpp@1"):
        assert get(name).knees == {} and get(name).headline_k is None
    assert get("cpp@2").knees == {"params": (5, 0.25)} and get("cpp@2").headline_k == 260.0


# -- headline ---------------------------------------------------------------------------------

def cfg(profile="cpp@2", extra=""):
    return f'schema = 1\n[scope]\ninclude = ["src/*"]\n[profiles]\ncpp = "{profile}"\n{extra}'


ZONES = f'''{K}
name = "device"
markers = ["KOKKOS_FUNCTION"]
{K}
name = "host"
'''
BODY = [params_fn(9, "a"), params_fn(14, "b"), params_fn(2, "c", "if (a0) { return 1; } return 0;"),
        params_fn(12, "d", "return a0 + a1;")]
DEVICE = "KOKKOS_FUNCTION\n" + params_fn(10, "dev")


def repo(tmp_path, files, config_text):
    tmp_path.mkdir(exist_ok=True)
    git(tmp_path, "init", "-q", "-b", "main")
    commit(tmp_path, {".codehealth/config.toml": config_text, **files}, "base")
    return tmp_path


def scan(r, tmp_path, name="s.json"):
    out = tmp_path.parent / f"{tmp_path.name}-{name}"
    assert main(["scan", "--repo", str(r), "--json", str(out)]) == 0
    return json.loads(out.read_text())


def test_headline_formula_cpp_only(tmp_path):
    files = {"src/a.cpp": "".join(BODY), "src/m.py": "def f(a, b, c, d, e, g, h):\n    return a\n"}
    data = scan(repo(tmp_path, files, cfg()), tmp_path)
    fns = data["files"]["src/a.cpp"]["functions"]
    n, d = sum(f["nloc"] for f in fns), sum(f["debt"] for f in fns)
    h = data["totals"]["headline"]
    assert h["fn_nloc"] == n and h["debt"] == round(d, 2) and h["k"] == 260.0 and h["exclude_zones"] == []
    assert h["score"] == round(10 * math.exp(-1000 * d / n / 260), 2)
    assert h["debt_per_kloc"] == round(1000 * d / n, 2)
    assert data["totals"]["debt"] > h["debt"]          # the Python function's debt stays out
    assert list(data["totals"])[-1] == "headline"


def test_headline_is_split_invariant(tmp_path):
    one = scan(repo(tmp_path / "one", {"src/a.cpp": "".join(BODY)}, cfg()), tmp_path / "one")
    two = scan(repo(tmp_path / "two", {"src/a.cpp": "".join(BODY[:2]), "src/b.cpp": "".join(BODY[2:])}, cfg()),
               tmp_path / "two")
    assert one["totals"]["headline"] == two["totals"]["headline"]


def test_no_headline_under_cpp1(tmp_path, capsys):
    zc = cfg("cpp@1", ZONES)
    data = scan(repo(tmp_path, {"src/a.cpp": "".join(BODY)}, zc), tmp_path)
    assert "headline" not in data["totals"]
    assert all("score" not in z for z in data["zones"].values())
    out = capsys.readouterr().out
    assert "headline " not in out.replace("test_no_headline", "") and "score" not in out


def test_text_token_and_zone_column(tmp_path, capsys):
    r = repo(tmp_path, {"src/a.cpp": "".join(BODY), "src/k.hpp": DEVICE}, cfg(extra=ZONES + H + '\nexclude_zones = ["device"]\n'))
    data = scan(r, tmp_path)
    out = capsys.readouterr().out
    h = data["totals"]["headline"]
    assert (f"headline {h['score']:.2f} ({h['debt_per_kloc']}/kNLOC of {h['fn_nloc']} fn NLOC, k 260, out: device), "
            "health ") in out
    assert " score" in out
    zrow = next(ln for ln in out.splitlines() if ln.startswith("device "))
    assert zrow.split()[-1] == f"{data['zones']['device']['score']:.2f}"


def test_exclude_zones(tmp_path):
    files = {"src/a.cpp": "".join(BODY), "src/k.hpp": DEVICE}
    plain = scan(repo(tmp_path / "p", files, cfg(extra=ZONES)), tmp_path / "p")
    excl = scan(repo(tmp_path / "x", files, cfg(extra=ZONES + H + '\nexclude_zones = ["device"]\n')), tmp_path / "x")
    assert plain["zones"] == excl["zones"] and plain["totals"]["debt"] == excl["totals"]["debt"]
    assert plain["zones"]["device"]["score"] is not None and plain["zones"]["device"]["functions"] == 1
    hp, hx = plain["totals"]["headline"], excl["totals"]["headline"]
    assert hx["exclude_zones"] == ["device"] and hx["fn_nloc"] < hp["fn_nloc"] and hx["debt"] < hp["debt"]
    host = excl["zones"]["host"]
    assert hx["fn_nloc"] == host["fn_nloc"] and hx["score"] == host["score"]


def test_exclude_zones_leaves_diff_and_gate_verdicts(tmp_path):
    files = {"src/a.cpp": "".join(BODY), "src/k.hpp": DEVICE}
    outs = []
    for i, extra in enumerate((ZONES, ZONES + H + '\nexclude_zones = ["device"]\n')):
        r = repo(tmp_path / str(i), files, cfg(extra=extra))
        git(r, "checkout", "-qb", "work")
        commit(r, {"src/a.cpp": "".join(BODY) + params_fn(13, "e")}, "more")
        j = tmp_path / f"d{i}.json"
        rc = main(["diff", "--repo", str(r), "--base", "main", "--head", "HEAD", "--json", str(j)])
        d = json.loads(j.read_text())
        d.pop("meta", None)
        outs.append((rc, d))
    assert outs[0] == outs[1] and "headline" not in json.dumps(outs[0][1])


def test_zone_without_functions_has_null_score(tmp_path):
    data = scan(repo(tmp_path, {"src/a.cpp": "".join(BODY)}, cfg(extra=ZONES)), tmp_path)
    assert data["zones"]["device"]["score"] is None and data["zones"]["host"]["score"] is not None


def test_group_totals_carry_headline(tmp_path):
    out = tmp_path.parent / f"{tmp_path.name}-g.json"
    r = repo(tmp_path, {"src/a.cpp": "".join(BODY)}, cfg())
    assert main(["scan", "--repo", str(r), "--json", str(out), "--group-depth", "1"]) == 0
    g = json.loads(out.read_text())["groups"]["src"]
    assert g["headline"]["fn_nloc"] > 0 and list(g)[-1] == "headline"


# -- config -----------------------------------------------------------------------------------

def check(text):
    return config.check(text)


@pytest.mark.parametrize("extra,needle", [
    (H + '\nexclude_zones = ["device"]\n', "needs [[zones]]"),
    (ZONES + H + '\nexclude_zones = ["gpu"]\n', "'gpu', not a zone"),
    (ZONES + H + '\nexclude_zones = ["-"]\n', "'-', not a zone"),
    (ZONES + H + '\nexclude_zones = ["device", "host"]\n', "excludes every zone"),
    (ZONES + H + '\nlimit = 3\n', "unknown key 'limit'"),
    (ZONES + H + '\nexclude_zones = "device"\n', "must be a list of zone names"),
    (ZONES + H + '\nexclude_zones = [1]\n', "must be a list of zone names"),
    (ZONES + H + '\nexclude_zones = ["device", "device"]\n', "names a zone twice"),
    ("[headline.x]\n", "unknown key 'x'"),
])
def test_headline_config_errors(extra, needle):
    _, bad = check(cfg(extra=extra))
    assert any(needle in b for b in bad), bad
    with pytest.raises(ValueError, match="headline"):
        config.parse(cfg(extra=extra), "t")


def test_headline_needs_headline_profile():
    text = cfg("cpp@1", ZONES + H + '\nexclude_zones = ["device"]\n')
    _, bad = check(text)
    assert any("needs a profile with a headline score" in b for b in bad), bad
    with pytest.raises(ValueError, match="headline score"):
        config.parse(text, "t")


def test_headline_config_info_line():
    info, bad = check(cfg(extra=ZONES + H + '\nexclude_zones = ["device"]\n'))
    assert not bad and "headline: k 260 (cpp@2), zones out: device" in info
    info, _ = check(cfg(extra=ZONES))
    assert not any(i.startswith("headline") for i in info)
    assert config.HEADLINE_KEY in config.TOP_KEYS


def test_headline_without_cpp_functions_is_null(tmp_path, capsys):
    """Every C++ function in an excluded zone: score null, text `headline -` (not a perfect 10)."""
    files = {"src/k.hpp": DEVICE, "src/m.py": "def f(a):\n    return a\n"}
    r = repo(tmp_path, files, cfg(extra=ZONES + H + '\nexclude_zones = ["device"]\n'))
    data = scan(r, tmp_path)
    h = data["totals"]["headline"]
    assert h["score"] is None and h["fn_nloc"] == 0
    assert data["zones"]["host"]["score"] is None and data["zones"]["device"]["score"] is not None
    assert main(["scan", "--repo", str(r)]) == 0
    assert "headline - (0.0/kNLOC of 0 fn NLOC, k 260, out: device), " in capsys.readouterr().out


def test_empty_headline_table_without_zones_is_allowed():
    _, bad = check(cfg(extra=H + "\n"))
    assert bad == []


def test_two_headline_constants_are_rejected():
    from dataclasses import replace
    p2 = get("cpp@2")
    bad = config._headline_problems({config.HEADLINE_KEY: {}}, replace(p2, name="x", headline_k=100.0),
                                    {"cpp": p2})
    assert any("different headline constants" in b for b in bad), bad


# cpp@2 rule "param_names": parameter names from the declarators (peclet-health, 2026-11-28)

def _sig_names(sig):
    import lizard
    from cce_code_health.cpp_backend import param_names
    f = lizard.analyze_file.analyze_source_code("a.cpp", f"void f({sig}) {{ }}\n").function_list[0]
    return param_names(f)


@pytest.mark.parametrize("sig,names", [
    ("Kokkos::View<double*> x, int n = 3", {"x", "n"}),
    ("const Kokkos::View<int**, Kokkos::LayoutRight>& y", {"y"}),
    ("Kokkos::View<double*>::HostMirror h, std::map<int, double> m", {"h", "m"}),
    ("Foo<Bar<int>> const& q, double KOKKOS_RESTRICT* p, T&&... args", {"q", "p", "args"}),
    ("int a[3], int b, double m[2][3], [[maybe_unused]] Comm comm", {"a", "b", "m", "comm"}),
    ("int, const int, const Kokkos::View<int*>&, Kokkos::View<int*>, const MyType", set()),
])
def test_param_names_from_declarators(sig, names):
    assert _sig_names(sig) == names


VIEWCAP = """\
void launch(Kokkos::View<double*> x, Kokkos::View<double*> y, int n) {
  auto z = x;
  Kokkos::parallel_for(n, KOKKOS_LAMBDA(const int i) { y(i) = x(i) + z(i); });
}
"""


def test_view_parameter_is_a_capture_in_cpp2_only():
    caps = {p: {f.name: f.captures for f in analyze("v.cpp", VIEWCAP, get(p)).functions}
            for p in ("cpp@1", "cpp@2")}
    assert caps["cpp@1"]["launch::lambda#1"] == 1      # frozen: lizard names x and y "Kokkos"
    assert caps["cpp@2"]["launch::lambda#1"] == 3      # x, y, z


# cpp@2 rule "array_params": lizard drops declarators that end in an extent (`double w[3]`) from
# its parameter count; cpp@2 counts them (Desk card cce-cpp2-numbers). cpp@0 and cpp@1 stay frozen.

ARRAYS = """\
void f(const double w[3], int a, double b[2][3], int c) { }
void g(int y[] = nullptr, int z) { }
template <int N> void t(double (&w)[N], int n) { }
void m([[maybe_unused]] int u[4]) { }
void h(int a, int b) { }
void v(int, ...) { }
"""


def test_array_parameters_count_in_cpp2_only():
    counts = {p: {f.name: f.params for f in analyze("a.cpp", ARRAYS, get(p)).functions}
              for p in ("cpp@0", "cpp@1", "cpp@2")}
    assert counts["cpp@0"] == counts["cpp@1"] == {"f": 2, "g": 2, "t": 1, "m": 0, "h": 2, "v": 1}
    assert counts["cpp@2"] == {"f": 4, "g": 2, "t": 2, "m": 1, "h": 2, "v": 1}


KARRAY = """\
void launch(int n) {
  Kokkos::parallel_for(n, [=](const int i, double w[3], int j[2]) { use(i, w, j); });
}
"""


def test_array_parameters_of_kernel_lambdas_count_in_cpp2():
    p = {f.name: f.params for f in analyze("k.cpp", KARRAY, get("cpp@2")).functions}
    assert p["launch::lambda#1"] == 3
