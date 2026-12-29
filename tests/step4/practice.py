"""A door with a fake AI behind it, and one whole case that uses it."""

from aisre.foundation.cases import OneCase
from aisre.foundation.forms import Form, Text
from aisre.gateway.door import Door
from tests.step2.practice import alarm


class Small(Form):
    """A little form, for the tests of the door alone."""
    word: Text


def quick(settings, **more):
    """The same limits, but without the waiting between two tries."""
    return settings.model_copy(update={"ai_waits_seconds": (0, 0)} | more)


def ask(store, settings, ai, seconds=60, text="What do you see?", job="investigate"):
    if store.case(1) is None:
        store.add_case(alarm("INC-010"))
    return Door(1, store, settings, ai).ask(job, "Answer in the form.", text, Small, lambda form: f"It said {form.word}", seconds)


def run(store, settings, ai, name="INC-010"):
    """One case up to the end of its investigation, or the same one again. The judge has its own tests in step 5."""
    case, _ = store.add_case(alarm(name))
    if case.state == "stopped":
        assert store.start_again(case.number)
    one = OneCase(store.take_next(), store, settings, ai)
    while not one.investigated and one.next() is None:
        pass
    store.set_state(case.number, "stopped")
    return case.number


def kinds(store, number=1):
    """Without the gate, which has its own tests in step 9."""
    return [step.kind for step in store.steps(number) if step.kind != "judged"]


def pick(tool="search_logs", **more):
    return {"tool": tool, "could_show": "Whether it fails there too"} | more


def round_of(*tests, favourite="The new version cut the connections", **more):
    return {"favourite": favourite, "tests": list(tests), "done": not tests} | more
