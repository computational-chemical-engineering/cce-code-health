"""Anti-gaming checks for `diff` and `gate` (docs/briefs/antigaming-verdict.md, OpenFlowsheet report
2026-12-19): a backend's own ignore marker drops a function (complexipy) or the rest of a file (lizard),
which codehealth would score as 0 debt, so a touched file may not gain one."""
import pytest
from test_gate import MOD, edit, gate, repo  # noqa: F401 (repo is a fixture)
from test_git import commit, git

from cce_code_health.cli import main

BIG = "def big(x):{mark}\n    y = 0\n" + "".join(
    f"    if x == {i}:\n        for j in range(x):\n            if j and x or j:\n                y += j\n"
    for i in range(6)) + "    return y\n"


@pytest.mark.parametrize("mark", ["  # noqa: complexipy", "  #COMPLEXIPY:ignore"])
def test_added_complexipy_marker_fails_diff_and_gate(repo, capsys, mark):
    edit(repo, "pkg/mod.py", MOD + "\n\n" + BIG.format(mark=""))
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "big")
    edit(repo, "pkg/mod.py", MOD + "\n\n" + BIG.format(mark=mark))
    assert main(["diff", "--repo", str(repo)]) == 1
    out = capsys.readouterr().out
    assert "FAIL pkg/mod.py:" in out and "added backend ignore marker" in out
    assert gate(repo) == 1
    assert "added backend ignore marker" in capsys.readouterr().out


def test_existing_marker_left_unchanged_passes(repo, capsys):
    edit(repo, "pkg/mod.py", MOD + "\n\n" + BIG.format(mark="  # noqa: complexipy"))
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "marked")
    edit(repo, "pkg/mod.py", "# a comment\n" + MOD + "\n\n" + BIG.format(mark="  # noqa: complexipy"))
    main(["diff", "--repo", str(repo)])
    assert "ignore marker" not in capsys.readouterr().out


CPP_CFG = 'schema = 1\n[profiles]\ncpp = "cpp@2"\n[scope]\ninclude = ["src/*"]\n'
CPP = "int f(int x) {\n  int y = 0;\n" + "".join(
    f"  if (x == {i}) {{ for (int j = 0; j < x; ++j) {{ if (j && x || j) y += j; }} }}\n"
    for i in range(8)) + "  return y;\n}\n"


@pytest.mark.parametrize("mark", ["// #lizard forgive\n", "/* #lizard forgive(ccn) */\n",
                                  "// GENERATED CODE follows\n"])
def test_added_lizard_marker_fails_diff(tmp_path, capsys, mark):
    git(tmp_path, "init", "-q", "-b", "main")
    commit(tmp_path, {".codehealth/config.toml": CPP_CFG, "src/a.cpp": CPP})
    (tmp_path / "src/a.cpp").write_text(mark + CPP)
    assert main(["diff", "--repo", str(tmp_path)]) == 1
    assert "src/a.cpp:1: added backend ignore marker" in capsys.readouterr().out


def test_lizard_forgives_metric_list_is_harmless(tmp_path, capsys):
    git(tmp_path, "init", "-q", "-b", "main")
    commit(tmp_path, {".codehealth/config.toml": CPP_CFG, "src/a.cpp": CPP})
    (tmp_path / "src/a.cpp").write_text("/* #lizard forgives(ccn) */\n" + CPP)   # lizard keeps f
    main(["diff", "--repo", str(tmp_path)])
    assert "ignore marker" not in capsys.readouterr().out


# Review aids (info only): shape over the touched files, debt flow between files, files that leave scope.

HALF = "def {name}(x):\n    y = 0\n" + "".join(
    f"    if x == {i}:\n        for j in range(x):\n            if j and x or j:\n                y += j\n"
    for i in range(3)) + "    return y\n"


def _commit_all(repo, msg):
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", msg)


def test_shape_row_shows_a_split_keeps_cognitive(repo, capsys):
    edit(repo, "pkg/mod.py", MOD + "\n\n" + BIG.format(mark=""))
    _commit_all(repo, "big")
    split = HALF.format(name="_a") + "\n\n" + HALF.format(name="_b") + "\n\ndef big(x):\n    return _a(x) + _b(x)\n"
    edit(repo, "pkg/mod.py", MOD + "\n\n" + split)
    main(["diff", "--repo", str(repo), "--json", str(repo.parent / "d.json")])
    out = capsys.readouterr().out
    import json
    shape = json.loads((repo.parent / "d.json").read_text())["shape"]["python"]
    assert shape["base"]["functions"] == 2 and shape["head"]["functions"] == 4
    assert shape["head"]["cognitive"] == shape["base"]["cognitive"] - 0    # pure split: flat
    assert f"shape (touched, python): functions 2 -> 4, cognitive {shape['base']['cognitive']} -> " in out


def test_debt_flow_of_a_move_between_files_is_relocated_share_one(repo, capsys):
    edit(repo, "pkg/mod.py", MOD + "\n\n" + BIG.format(mark=""))
    _commit_all(repo, "big")
    edit(repo, "pkg/mod.py", MOD)
    edit(repo, "pkg/other.py", BIG.format(mark=""))
    git(repo, "add", "pkg/other.py")
    main(["diff", "--repo", str(repo), "--json", str(repo.parent / "d.json")])
    out = capsys.readouterr().out
    import json
    flow = json.loads((repo.parent / "d.json").read_text())["debt_flow"]
    assert flow["fell_files"] == 1 and flow["rose_files"] == 1 and flow["relocated_share"] == 1.0
    assert "debt flow: fell" in out and "(relocated share 1.00)" in out


def test_rename_out_of_scope_warns(repo, capsys):
    edit(repo, "pkg/big.py", BIG.format(mark=""))
    _commit_all(repo, "big")
    (repo / "out").mkdir()
    git(repo, "mv", "pkg/big.py", "out/big.py")
    main(["diff", "--repo", str(repo)])
    assert "WARNING left scope: pkg/big.py -> out/big.py (debt " in capsys.readouterr().out


# [diff] (opt-in): strict fails new allow suppressions and a config change that lowers the head's debt or
# drops a file from scope; max_relocated bounds the relocated share. A config change always warns.

from test_gate import CONFIG  # noqa: E402


def _set_config(repo, text, msg="cfg"):
    edit(repo, ".codehealth/config.toml", text)
    _commit_all(repo, msg)


def test_config_change_warns_with_rescore(repo, capsys):
    edit(repo, "pkg/big.py", BIG.format(mark=""))
    _commit_all(repo, "big")
    edit(repo, ".codehealth/config.toml", CONFIG.replace('include = ["pkg/*"]',
                                                         'include = ["pkg/*"]\nexclude = ["pkg/big.py"]'))
    assert main(["diff", "--repo", str(repo)]) == 0                       # warning only by default
    out = capsys.readouterr().out
    assert "WARNING config changed: scope files 3 -> 2, head debt " in out and "(head cfg)" in out


def test_strict_fails_config_loosening_and_new_suppression(repo, capsys):
    _set_config(repo, CONFIG + "\n[diff]\nstrict = true\n")
    edit(repo, "pkg/big.py", BIG.format(mark=""))
    _commit_all(repo, "big")
    (repo / ".codehealth/config.toml").write_text((CONFIG + "\n[diff]\nstrict = true\n").replace(
        'include = ["pkg/*"]', 'include = ["pkg/*"]\nexclude = ["pkg/big.py"]'))
    assert main(["diff", "--repo", str(repo)]) == 1
    out = capsys.readouterr().out
    assert "FAIL config change (strict): pkg/big.py leaves scope" in out
    git(repo, "checkout", "-q", "--", ".codehealth/config.toml")
    edit(repo, "pkg/big.py", "# codehealth: allow cognitive -- test\n" + BIG.format(mark=""))
    assert main(["diff", "--repo", str(repo)]) == 1
    assert "FAIL new suppression (strict) pkg/big.py:" in capsys.readouterr().out


def test_max_relocated_fails_a_move(repo, capsys):
    _set_config(repo, CONFIG + "\n[diff]\nmax_relocated = 0.2\n")
    edit(repo, "pkg/mod.py", MOD + "\n\n" + BIG.format(mark=""))
    _commit_all(repo, "big")
    edit(repo, "pkg/mod.py", MOD)
    edit(repo, "pkg/other.py", BIG.format(mark=""))
    git(repo, "add", "pkg/other.py")
    assert main(["diff", "--repo", str(repo)]) == 1
    assert "FAIL relocated share 1.00 > max_relocated 0.2" in capsys.readouterr().out


@pytest.mark.parametrize("table,msg", [("strict = 1", "[diff] strict must be true or false"),
                                       ("max_relocated = 1.5", "[diff] max_relocated must be a number in [0, 1]"),
                                       ("other = 1", "unknown key 'other' in [diff]")])
def test_diff_table_is_checked(table, msg):
    from cce_code_health import config
    info, bad = config.check(f"schema = 1\n[diff]\n{table}\n")
    assert msg in bad
