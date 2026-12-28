"""A judge's answer for INC-010, and one whole case with it."""

from aisre.foundation.cases import work_on
from aisre.proof.fake_ai import FakeAI, good
from tests.step2.practice import alarm
from tests.step4.practice import pick, round_of

BELIEF = "THE FIRST AI BELIEVES THIS"
CHANGE = {"INC-010": "c6611ad", "INC-007": "cd8df66", "INC-013": "90854f3"}


def rounds_for(name):
    return [round_of(pick("can_reach", change=CHANGE[name], could_show=f"{BELIEF} one", would_sink=f"{BELIEF} two"), favourite=f"{BELIEF} three"),
            round_of(done=True, sink_test=6, favourite=f"{BELIEF} four")]


def said(text, *receipts):
    return {"text": text, "receipts": list(receipts)}


def idea(sentence="A new version cut checkout's database connections from 50 to 5", **more):
    return {"sentence": sentence, "family": "config regression", "change": "c6611ad", "receipts_for": [3, 4, 6], "receipts_against": [], "link_only_in_code": None} | more


def verdict(**more):
    return {
        "causes": [idea(), idea("Something is missing in the records", family="insufficient evidence", change=None, receipts_for=[], receipts_against=[5])],
        "tie": False,
        "noticed": [said("4 in 10 tries to check out failed.", 2)],
        "happened": [said("At 14:02:13 a new version went live.", 4)],
        "how_bad": [said("978 of 2,418 checkout requests failed.", 2)],
        "how_we_know": [said("978 of 979 errors say the same.", 3), said("The change can reach the page that fails.", 6)],
        "not_the_cause": [said("No minute is missing in the records.", 5)],
        "not_checked": ["Why the database got smaller"],
        "action": "go back", "switch": None, "vendor": None, "fault_in": "checkout", "wrong_charges": False,
    } | more


def only(*causes, **more):
    """An answer with nothing in it but its causes. The numbers of INC-010 don't stand on the receipts of another incident."""
    return verdict(causes=list(causes), noticed=[], happened=[], how_bad=[], how_we_know=[], not_the_cause=[], fault_in=None, **more)


def run(store, settings, *judged, name="INC-010", rounds=None):
    """From the alarm to the report. Gives the fake AI back, so a test can see what it was asked."""
    ai = FakeAI([one if not isinstance(one, dict) else good(one) for one in (*(rounds_for(name) if rounds is None else rounds), *judged)])
    case, _ = store.add_case(alarm(name))
    if case.state == "stopped":
        assert store.start_again(case.number)
    store.set_state(case.number, work_on(store.take_next(), store, settings, ai))
    return ai


def everything(report):
    return [claim for part in (report.noticed, report.happened, report.how_bad, report.how_we_know, report.not_the_cause) for claim in part]
