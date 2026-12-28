"""Every step's seconds, tokens and cost go to Langfuse. If Langfuse is down, the case just goes on."""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from aisre.foundation.app import create_app
from aisre.foundation.cases import work_on
from aisre.foundation.privacy import hide
from aisre.proof.fake_ai import FakeAI, good
from aisre.timeline import langfuse
from aisre.timeline.langfuse import form_for_langfuse, sender
from tests.conftest import PASSCODE
from tests.step1.test_worker import until
from tests.step2.practice import alarm
from tests.step5.practice import rounds_for, run, verdict

KEY = "sk-lf-only-for-tests"


@pytest.fixture
def stands_in():
    """A server that stands in for Langfuse and keeps what it gets. status: what it answers."""
    class Keeps(BaseHTTPRequestHandler):
        got, status, slow = [], 200, 0

        def do_POST(self):
            Keeps.got.append((self.path, dict(self.headers), json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
            time.sleep(Keeps.slow)
            self.send_response(Keeps.status)
            self.end_headers()

        def log_message(self, *_):
            pass
    server = HTTPServer(("127.0.0.1", 0), Keeps)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    Keeps.address = f"http://127.0.0.1:{server.server_port}"
    yield Keeps
    server.shutdown()


def with_keys(settings, address):
    return settings.model_copy(update={"langfuse_secret_key": SecretStr(KEY), "langfuse_project_id": "p1", "langfuse_host": address})


def one_case(settings, name="INC-010", judged=None):
    """From the alarm to the answer, through the real app with its worker."""
    ai = FakeAI([good(one) for one in (*rounds_for(name), *([judged or verdict()] * 2))])
    with TestClient(create_app(settings, lambda case, store: work_on(case, store, settings, ai)), base_url="https://testserver") as client:
        client.post("/api/passcode", content=PASSCODE)
        client.post("/api/cases", json=alarm(name).model_dump(mode="json"))
        until(lambda: client.get("/api/cases/1").json()["case"]["state"] not in ("waiting", "working"), seconds=20)
        body = client.get("/api/cases/1").json()
        time.sleep(0.5)
        return body


def spans(got):
    [(_, _, sent)] = got
    return sent["resourceSpans"][0]["scopeSpans"][0]["spans"]


def has(span):
    return {one["key"]: next(iter(one["value"].values())) for one in span["attributes"]}


def test_langfuse_and_the_page_show_the_same_steps_seconds_tokens_and_cost(settings, stands_in):
    body = one_case(with_keys(settings, stands_in.address))
    [(path, headers, _)] = stands_in.got
    assert path == "/api/public/otel/v1/traces" and headers["Authorization"] == f"Bearer {KEY}" and headers["Langfuse-Project-Id"] == "p1"
    whole, *steps = spans(stands_in.got)
    assert "INC-010" in whole["name"] and len(steps) == len(body["steps"])
    assert {one["traceId"] for one in steps} == {whole["traceId"]} and {one["parentSpanId"] for one in steps} == {whole["spanId"]}
    assert len({one["spanId"] for one in steps}) == len(steps)
    for span, step in zip(steps, body["steps"], strict=True):
        assert abs((int(span["endTimeUnixNano"]) - int(span["startTimeUnixNano"])) / 1e9 - step["seconds"]) < 0.001
        told = has(span)
        assert (told["langfuse.observation.type"] == "generation") == (step["tokens"] > 0)
        if step["tokens"]:
            assert json.loads(told["langfuse.observation.usage_details"]) == {"total": step["tokens"]}
            assert json.loads(told["langfuse.observation.cost_details"]) == {"total": step["usd"]}
    cost = sum(json.loads(has(one)["langfuse.observation.cost_details"])["total"] for one in steps if "langfuse.observation.cost_details" in has(one))
    assert cost == pytest.approx(body["case"]["usd"]) and cost > 0


@pytest.mark.parametrize("trouble", ["nobody there", "says no", "never answers"])
def test_langfuse_is_down_and_the_case_just_goes_on(settings, stands_in, monkeypatch, caplog, trouble):
    monkeypatch.setattr(langfuse, "LONGEST_WAIT", 0.3)
    stands_in.status, stands_in.slow = (500, 0) if trouble == "says no" else (200, 1 if trouble == "never answers" else 0)
    body = one_case(with_keys(settings, "http://127.0.0.1:1" if trouble == "nobody there" else stands_in.address))
    assert body["case"]["state"] == "cause found" and body["steps"][-1]["kind"] == "report ready"
    until(lambda: "Langfuse didn't take case 1" in caplog.text)
    assert "The case is safe" in caplog.text and KEY not in caplog.text


@pytest.mark.parametrize("keys", [{}, {"langfuse_secret_key": SecretStr(""), "langfuse_project_id": ""}, {"langfuse_secret_key": SecretStr(KEY)}])
def test_without_both_keys_nothing_is_sent(settings, keys):
    assert sender(settings.model_copy(update=keys)) is None


def test_promise_8_no_email_and_no_card_digits_go_to_langfuse(store, settings):
    """INC-013's alarm holds an email and four card digits. And one more time by hand, past the store that hides them already."""
    run(store, settings, verdict(causes=[]), verdict(causes=[]), name="INC-013")
    sent = form_for_langfuse(store.case(1), store.steps(1), settings.ai_model)
    assert hide(sent) == sent
    leaky = [step.model_copy(update={"text": "jane.doe@mail.example paid with card ending 4242"}) for step in store.steps(1)]
    sent = json.dumps(form_for_langfuse(store.case(1), leaky, settings.ai_model))
    assert "jane.doe" not in sent and "4242" not in sent and "[email]" in sent


def test_a_case_that_goes_on_sends_only_its_new_steps(settings, stands_in):
    """Langfuse would count a step twice if it came twice."""
    settings = with_keys(settings, stands_in.address)
    with TestClient(create_app(settings, lambda case, store: store.add_step(case.number, "measured", seconds=0.1) and "stopped"), base_url="https://testserver") as client:
        client.post("/api/passcode", content=PASSCODE)
        client.post("/api/cases", json=alarm("INC-010").model_dump(mode="json"))
        until(lambda: len(stands_in.got) == 1)
        client.post("/api/cases/1/start")
        until(lambda: len(stands_in.got) == 2)
    assert [len(one[2]["resourceSpans"][0]["scopeSpans"][0]["spans"]) for one in stands_in.got] == [2, 2]
