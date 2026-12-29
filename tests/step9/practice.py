"""One alarm of the storm sent alone, with what the real AI answered on 29 December 2026."""

import json
from pathlib import Path

from aisre.foundation.cases import work_on
from aisre.gateway.door import Reply
from aisre.proof.fake_ai import FakeAI
from tests.step2.practice import alarm

ALONE = {"disk_of_web_2": 4, "auth_alone": 8, "checkout_alone": 11}  # which of the 20 alarms


def alone(name):
    whole = alarm("INC-008")
    return whole.model_copy(update={"alerts": [whole.alerts[ALONE[name] - 1]]})


def saved(name):
    return [Reply(**one) for one in json.loads(Path(__file__).with_name(f"saved_{name}.json").read_text())]


def run_alone(store, settings, name):
    """The judge gets its one more try, and says the same again."""
    said = saved(name)
    case, _ = store.add_case(alone(name))
    ai = FakeAI([*said, said[-1]])
    store.set_state(case.number, work_on(store.take_next(), store, settings, ai))
    return ai


def checks(store, number=1):
    return {one.name: one for one in store.reports(number)[-1].checks}
