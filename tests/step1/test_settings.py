import os
import subprocess
import sys

import pytest

from aisre.foundation.settings import SettingsProblem, load_settings

KEYS = {"PASSCODE": "a-long-test-passcode", "DATABASE_URL": "postgresql://localhost/test"}


@pytest.fixture(autouse=True)
def only_test_keys(monkeypatch):
    for name, value in KEYS.items():
        monkeypatch.setenv(name, value)


@pytest.mark.parametrize("missing", KEYS)
def test_a_missing_key_is_named(monkeypatch, missing):
    monkeypatch.delenv(missing)
    with pytest.raises(SettingsProblem) as problem:
        load_settings(env_file=None)
    assert missing in str(problem.value)
    for name in KEYS.keys() - {missing}:
        assert name not in str(problem.value)


@pytest.mark.parametrize("bad", ["", "too-short"])
def test_a_weak_passcode_is_refused_but_never_printed(monkeypatch, bad):
    monkeypatch.setenv("PASSCODE", bad)
    with pytest.raises(SettingsProblem) as problem:
        load_settings(env_file=None)
    assert "PASSCODE" in str(problem.value)
    assert not bad or bad not in str(problem.value)


def test_the_server_does_not_start_without_a_key(tmp_path):
    env = {k: v for k, v in os.environ.items() if k != "PASSCODE"}
    env["PYTHONPATH"] = os.getcwd()
    # An empty folder, so the real .env is never read.
    run = subprocess.run(
        [sys.executable, "-m", "uvicorn", "--factory", "aisre.foundation.app:create_app", "--port", "0"],
        cwd=tmp_path, env=env, capture_output=True, text=True, timeout=30,
    )
    assert run.returncode != 0
    assert "PASSCODE" in run.stderr
    assert KEYS["DATABASE_URL"] not in run.stderr + run.stdout


def test_keys_are_hidden_when_printed():
    settings = load_settings(env_file=None)
    for value in KEYS.values():
        assert value not in repr(settings)


def test_the_limits_are_the_ones_in_the_spec():
    s = load_settings(env_file=None)
    assert (s.case_seconds, s.investigate_seconds) == (180, 120)
    assert (s.ai_call_seconds, s.ai_tries, s.ai_waits_seconds) == (80, 3, (2, 4))
    assert (s.ai_calls_per_case, s.picked_tests_per_case) == (15, 10)
    assert (s.usd_per_case, s.usd_per_day, s.usd_for_project) == (0.25, 2, 20)
    assert (s.usd_already_spent, s.usd_warn_at) == (4.12, 15)
    assert (s.minutes_before, s.lines_per_answer, s.cases_at_once) == (30, 30, 1)
    assert (s.ai_model, s.ai_thinking) == ("gemini-4-hydrogen", "medium")
