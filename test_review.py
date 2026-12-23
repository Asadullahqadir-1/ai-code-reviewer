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
