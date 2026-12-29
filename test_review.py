import pytest

import review as app
from review import Finding, Review, number_lines, review

DIFF = """diff --git a/app.py b/app.py
--- a/app.py
+++ b/app.py
@@ -1,3 +1,4 @@
 import os
-x = 1
+x = 2
+++ counter
 print(x)
@@ -10 +11 @@ def f():
-old
+new
"""


def test_line_numbers_follow_the_new_file():
    text, added = number_lines(DIFF)
    assert added == {"app.py": {2, 3, 11}}
    assert "2 +x = 2" in text and "4  print(x)" in text


def test_comments_on_unchanged_lines_are_dropped(monkeypatch):
    make = lambda file, line, severity: Finding(file=file, line=line, severity=severity, problem="p", fix="f")
    monkeypatch.setattr(app, "ask_json", lambda *a: Review(findings=[
        make("app.py", 2, "low"), make("app.py", 11, "high"), make("app.py", 1, "high"), make("other.py", 2, "high")]))
    assert [(f.line, f.severity) for f in review(DIFF)] == [(11, "high"), (2, "low")]


def test_nothing_to_review_and_too_much_to_review(monkeypatch):
    monkeypatch.setattr(app, "ask_json", lambda *a: pytest.fail("the model should not be called"))
    assert review("") == []
    monkeypatch.setattr(app, "MAX_CHARS", 10)
    with pytest.raises(ValueError):
        review(DIFF)


def test_a_large_change_is_reviewed_file_by_file(monkeypatch):
    second = DIFF.replace("app.py", "web.py")
    size = len(number_lines(DIFF)[0])
    monkeypatch.setattr(app, "MAX_CHARS", size + 10)
    seen = []

    def fake(prompt, text, shape):
        name = "app.py" if "FILE app.py" in text else "web.py"
        seen.append(text)
        return Review(findings=[Finding(file=name, line=2, severity="low", problem="p", fix="f")])
    monkeypatch.setattr(app, "ask_json", fake)
    assert [f.file for f in review(DIFF + second)] == ["app.py", "web.py"]
    assert len(seen) == 2 and all(text.count("FILE ") == 1 for text in seen)


def test_the_file_that_is_too_large_is_named(monkeypatch):
    monkeypatch.setattr(app, "MAX_CHARS", 10)
    with pytest.raises(ValueError, match="app.py is too large"):
        review(DIFF)


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "app.py").write_text("x = 1\n")
    app.git("init")
    app.git("add", ".")
    app.git("-c", "user.name=T", "-c", "user.email=t@example.com", "commit", "-m", "start")
    monkeypatch.setattr("sys.argv", ["review.py"])
    return tmp_path


def test_new_files_are_mentioned_until_git_tracks_them(repo, monkeypatch, capsys):
    seen = []
    monkeypatch.setattr(app, "ask_json", lambda prompt, text, shape: seen.append(text) or Review(findings=[]))
    (repo / "new.py").write_text("y = 2\n")
    app.main()
    assert "Not reviewed" in capsys.readouterr().out and not seen
    app.git("add", "-N", ".")
    app.main()
    assert "Not reviewed" not in capsys.readouterr().out and "FILE new.py" in seen[0]


def test_generated_files_are_left_out(repo, monkeypatch):
    seen = []
    monkeypatch.setattr(app, "ask_json", lambda prompt, text, shape: seen.append(text) or Review(findings=[]))
    (repo / "web").mkdir()
    for name in ("package-lock.json", "web/yarn.lock", "web/site.min.js", "web/site.js"):
        (repo / name).write_text("x\n")
    app.git("add", ".")
    monkeypatch.chdir(repo / "web")  # the whole project is reviewed, wherever the command runs
    (repo / "app.py").write_text("x = 2\n")
    app.main()
    assert [line for line in seen[0].splitlines() if line.startswith("FILE")] == ["FILE app.py", "FILE web/site.js"]


def test_less_serious_problems_can_be_hidden(monkeypatch, capsys):
    found = [Finding(file="a.py", line=1, severity=s, problem=f"{s} problem", fix="x") for s in ("medium", "low")]
    monkeypatch.setattr(app, "git", lambda *a: "")
    monkeypatch.setattr(app, "review", lambda diff: found)
    monkeypatch.setattr("sys.argv", ["review.py", "main", "--min", "medium"])
    app.main()
    out = capsys.readouterr().out
    assert "medium problem" in out and "low problem" not in out and "1 less serious" in out
    monkeypatch.setattr("sys.argv", ["review.py", "--min", "huge"])
    with pytest.raises(SystemExit, match="Usage"):
        app.main()


def test_the_review_can_be_saved_as_a_checklist(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "git", lambda *a: "")
    monkeypatch.setattr(app, "review", lambda diff: [Finding(file="a.py", line=3, severity="high", problem="Crash", fix="Check it")])
    monkeypatch.setattr("sys.argv", ["review.py", "--save", str(tmp_path / "r.md"), "--min", "high"])
    with pytest.raises(SystemExit):  # serious problems still give exit code 1
        app.main()
    assert "- [ ] **high** `a.py:3` Crash\n  Fix: Check it" in (tmp_path / "r.md").read_text(encoding="utf-8")
    with pytest.raises(ValueError, match="already exists"):
        app.main()


def test_staged_leaves_out_changes_that_were_not_added(tmp_path, monkeypatch):
    import subprocess
    git = lambda *c: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *c], cwd=tmp_path, check=True, capture_output=True)
    (tmp_path / "a.py").write_text("one\n")
    git("init")
    git("add", ".")
    git("commit", "-m", "x")
    (tmp_path / "a.py").write_text("one\ntwo\n")
    git("add", ".")
    (tmp_path / "a.py").write_text("one\ntwo\nthree\n")
    monkeypatch.chdir(tmp_path)
    seen = []
    monkeypatch.setattr(app, "review", lambda diff: seen.append(diff) or [])
    for flags in ([], ["--staged"]):
        monkeypatch.setattr("sys.argv", ["review.py", *flags])
        app.main()
    assert "+three" in seen[0] and "+two" in seen[1] and "+three" not in seen[1]


def test_deleted_files_are_not_sent_to_the_model(repo, monkeypatch):
    seen = []
    monkeypatch.setattr(app, "review", lambda diff: seen.append(diff) or [])
    (repo / "app.py").unlink()
    app.main()
    assert seen == [""]


def test_a_repeated_comment_is_shown_once(monkeypatch):
    make = lambda severity, problem, line=2: Finding(file="app.py", line=line, severity=severity, problem=problem, fix="f")
    monkeypatch.setattr(app, "ask_json", lambda *a: Review(findings=[
        make("low", "Not closed"), make("high", "not  closed"), make("low", "Not closed", 3), make("low", "Other")]))
    assert [(f.severity, f.line, f.problem) for f in review(DIFF)] == [("high", 2, "not  closed"), ("low", 3, "Not closed"), ("low", 2, "Other")]


def test_problems_are_counted_by_severity(monkeypatch, capsys):
    monkeypatch.setattr(app, "git", lambda *a: "")
    monkeypatch.setattr(app, "review", lambda diff: [
        Finding(file="a.py", line=n, severity=s, problem="p", fix="f") for n, s in enumerate(("medium", "low", "low"))])
    monkeypatch.setattr("sys.argv", ["review.py"])
    app.main()
    assert "3 problem(s) found: 1 medium, 2 low." in capsys.readouterr().out


def test_only_one_folder_is_reviewed(repo, monkeypatch, capsys):
    seen = []
    monkeypatch.setattr(app, "ask_json", lambda prompt, text, shape: seen.append(text) or Review(findings=[]))
    (repo / "web").mkdir()
    (repo / "web" / "site.js").write_text("x\n")
    app.git("add", ".")
    (repo / "app.py").write_text("x = 2\n")
    (repo / "extra.py").write_text("new\n")
    monkeypatch.setattr("sys.argv", ["review.py", "--only", "web"])
    app.main()
    assert "FILE web/site.js" in seen[0] and "app.py" not in seen[0]
    assert "extra.py" not in capsys.readouterr().out


def test_files_in_reviewignore_are_left_out(repo, monkeypatch):
    seen = []
    monkeypatch.setattr(app, "ask_json", lambda prompt, text, shape: seen.append(text) or Review(findings=[]))
    (repo / "docs").mkdir()
    for name in ("docs/guide.md", "icon.svg", "main.py"):
        (repo / name).write_text("x\n")
    (repo / ".reviewignore").write_text("# not code\ndocs/**\n\n**/*.svg\n.reviewignore\n")
    app.git("add", ".")
    app.main()
    assert [line for line in seen[0].splitlines() if line.startswith("FILE")] == ["FILE main.py"]


def test_json_output_holds_nothing_else(monkeypatch, capsys):
    import json
    monkeypatch.setattr(app, "git", lambda *command: "new.py\n" if "ls-files" in command else "")
    monkeypatch.setattr(app, "review", lambda diff: [Finding(file="a.py", line=3, severity="low", problem="p", fix="f")])
    monkeypatch.setattr("sys.argv", ["review.py", "--json"])
    app.main()
    shown = capsys.readouterr()
    assert json.loads(shown.out) == [{"file": "a.py", "line": 3, "severity": "low", "problem": "p", "fix": "f"}]
    assert "Not reviewed" in shown.err


def test_a_form_feed_does_not_move_the_line_numbers():
    text, added = number_lines("+++ b/a.py\n@@ -0,0 +1,3 @@\n+a\x0cb\n+c\n+d\n")
    assert added == {"a.py": {1, 2, 3}} and "3 +d" in text


def test_file_names_with_other_letters(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    app.git("init")
    (tmp_path / "caf\u00e9.py").write_text("x = 1\n", encoding="utf-8")
    app.git("add", "-N", ".")
    assert number_lines(app.git("diff"))[1] == {"caf\u00e9.py": {1}}


def test_github_annotations_cannot_be_broken_by_the_text():
    found = Finding(file="a,b.py", line=3, severity="high", problem="100% wrong\n::error::fake", fix="Use x")
    assert app.annotation(found) == "::error file=a%2Cb.py,line=3::100%25 wrong%0A::error::fake%0AFix: Use x"
