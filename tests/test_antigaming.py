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
