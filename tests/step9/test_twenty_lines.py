"""The command for the workbook's 20 lines, tried with lines of our own. The real ones never stand in a test."""

import json

from aisre.proof.fake_ai import FakeAI, allows, down
from aisre.proof.twenty_lines import _in_the_repo, main


def made_up(folder, *texts):
    file = folder / "lines.jsonl"
    file.write_text("".join(json.dumps({"id": f"X-{n:02}", "text": text}) + "\n" for n, text in enumerate(texts, 1)))
    return file


def words(number):  # put together here, so the text itself isn't in the repo
    return " ".join(["GET", "/catalog/" + "z" * number, "200", f"{number}ms"])


def test_each_line_alone_kept_by_its_id_and_no_mark(tmp_path, capsys):
    ai = FakeAI([], lambda line: allows("zzzz" not in line))
    assert main([str(made_up(tmp_path, *[words(n) for n in range(1, 21)])), "--keep", str(tmp_path / "kept")], ai) == 0
    [kept] = (tmp_path / "kept").iterdir()
    rows = [json.loads(line) for line in kept.read_text().splitlines()]
    assert [row["id"] for row in rows] == [f"X-{n:02}" for n in range(1, 21)] and [row["decision"] for row in rows] == ["allow"] * 3 + ["refuse"] * 17
    assert len(ai.lines) == 20 and "/catalog/" not in kept.read_text()  # the lines themselves aren't copied
    said = capsys.readouterr().out
    assert "You score them" in said and not any(word in said.lower() for word in ("right", "wrong", "correct", " of 20"))


def test_with_the_ai_off_every_line_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr("aisre.gateway.door.wait", lambda _: None)
    assert main([str(made_up(tmp_path, *[words(n) for n in range(1, 21)])), "--keep", str(tmp_path / "kept")], FakeAI([], lambda line: down())) == 0
    [kept] = (tmp_path / "kept").iterdir()
    assert {json.loads(line)["decision"] for line in kept.read_text().splitlines()} == {"refuse"}


def test_a_line_that_stands_in_the_project_is_noticed(tmp_path, capsys):
    known = "Written before anybody had read the 20 test lines"
    assert main([str(made_up(tmp_path, words(3), known))]) == 1 and "X-02" in capsys.readouterr().out
    assert _in_the_repo([{"id": "X", "text": words(3)}]) == []
