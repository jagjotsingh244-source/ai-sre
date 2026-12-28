"""One door to the AI, and a usable answer. All with the fake AI."""

import json
import re
from pathlib import Path

import pytest

from aisre.gateway import gemini
from aisre.gateway.door import NoAnswer, Unusable
from aisre.proof.fake_ai import FakeAI, broken, cut_off, good, refused
from tests.step4.practice import Small, ask, kinds, quick

WAYS_TO_THE_AI = re.compile(r"aiplatform|generateContent|generativelanguage|print-access-token|metadata\.google|import (?:openai|anthropic)|google\.genai")


def test_no_other_folder_talks_to_the_ai():
    found = {file.parts[1] for file in Path("aisre").rglob("*.py") if WAYS_TO_THE_AI.search(file.read_text())}
    assert found == {"gateway"}


def test_a_question_comes_back_as_a_filled_in_form_with_its_seconds_tokens_and_cost(store, settings):
    assert ask(store, settings, FakeAI([good({"word": "pool"}, tokens_in=1000, tokens_out=100)])) == Small(word="pool")
    [step] = store.steps(1)
    assert (step.kind, step.text, step.tokens) == ("asked the AI", "It said pool", 1100)
    assert step.usd == pytest.approx(1000 * 1.5e-6 + 100 * 7.5e-6) and step.seconds >= 0


def test_repeated_tokens_cost_less(store, settings):
    ask(store, settings, FakeAI([good({"word": "pool"}, tokens_in=1000, tokens_cached=800, tokens_out=0)]))
    assert store.steps(1)[0].usd == pytest.approx(200 * 1.5e-6 + 800 * 0.075e-6)


def test_the_model_for_a_job_is_a_setting(store, settings):
    ai = FakeAI([good({"word": "a"})] * 3)
    ask(store, settings, ai)
    other = settings.model_copy(update={"ai_models": {"judge": "another-model"}, "usd_per_million_tokens": settings.usd_per_million_tokens | {"another-model": (1, 1, 1)}})
    ask(store, other, ai, job="judge")
    ask(store, other, ai)
    assert [question.model for question in ai.questions] == ["gemini-4-hydrogen", "another-model", "gemini-4-hydrogen"]
    assert ai.questions[0].thinking == "medium"


def test_a_model_without_a_price_is_never_asked(store, settings):
    ai = FakeAI([good({"word": "a"})])
    with pytest.raises(ValueError, match="price"):
        ask(store, settings.model_copy(update={"ai_model": "unknown"}), ai)
    assert not ai.questions


def test_the_ai_gets_hidden_text_only(store, settings):
    ai = FakeAI([good({"word": "a"})])
    ask(store, settings, ai, text="sam@mail.example paid with 4242 4242 4242 4242, card ending 4417")
    sent = ai.questions[0].text
    assert "[email]" in sent and "[card]" in sent and not re.search("sam@|4242|4417", sent)


@pytest.mark.parametrize("bad", [broken(), refused(), cut_off(), good({"wrong": "field"}), good([1])])
def test_a_bad_answer_is_thrown_away_and_asked_for_once_more(store, settings, bad):
    assert ask(store, settings, FakeAI([bad, good({"word": "pool"})])).word == "pool"
    assert kinds(store) == ["unusable answer", "asked the AI"]
    assert store.steps(1)[0].usd > 0  # it cost money, so it counts


def test_two_bad_answers_and_it_stops(store, settings):
    ai = FakeAI([broken(), cut_off(), good({"word": "never asked"})])
    with pytest.raises(Unusable, match="can't be used"):
        ask(store, settings, ai)
    assert len(ai.questions) == 2 and store.case(1).ai_calls == 2


def test_what_the_ai_wrote_wrongly_is_not_saved(store, settings):
    with pytest.raises(Unusable):
        ask(store, settings, FakeAI([broken("SECRET {"), good({"word": 3, "SECRET": 1})]))
    assert "SECRET" not in str(store.steps(1))


# How Google's answer is read. Nothing is sent.

def body(**more):
    return {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": "thinking", "thought": True}, {"text": '{"word": "a"}'}]}}],
            "usageMetadata": {"promptTokenCount": 10, "cachedContentTokenCount": 4, "candidatesTokenCount": 5, "thoughtsTokenCount": 7}} | more


def test_googles_answer_is_read_without_its_thoughts():
    reply = gemini.read(body())
    assert json.loads(reply.text) == {"word": "a"} and reply.end == "done"
    assert (reply.tokens_in, reply.tokens_cached, reply.tokens_out) == (10, 4, 12)  # thinking costs too


@pytest.mark.parametrize("reason,end", [("MAX_TOKENS", "cut off"), ("SAFETY", "refused"), ("MALFORMED_FUNCTION_CALL", "refused")])
def test_googles_bad_ends(reason, end):
    assert gemini.read(body(candidates=[{"finishReason": reason}])).end == end


def test_a_blocked_question_has_no_answer_at_all():
    assert gemini.read({"promptFeedback": {"blockReason": "OTHER"}}).end == "refused"


def test_only_some_problems_are_worth_another_try():
    assert [gemini.problem(code).again for code in (429, 500, 503, 504, 400, 401, 403, 404)] == [True] * 4 + [False] * 4
    assert isinstance(gemini.problem(503), NoAnswer)


def test_the_question_gives_the_ai_no_tool_of_googles_own(store, settings):
    ai = FakeAI([good({"word": "a"})])
    ask(store, settings, ai)
    sent = gemini.body(ai.questions[0])
    assert "tools" not in sent and sent["generationConfig"]["responseMimeType"] == "application/json"


@pytest.mark.parametrize(("bad", "then"), [(cut_off(), "low"), (broken(), "medium")])
def test_after_an_answer_that_was_cut_off_it_thinks_less(store, settings, bad, then):
    """Its thinking counts as part of the answer. The same question with the same thinking would be cut off again."""
    ai = FakeAI([bad, good({"word": "pool"})])
    ask(store, settings, ai)
    assert [one.thinking for one in ai.questions] == ["medium", then]
