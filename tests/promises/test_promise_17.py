"""A case is never stopped by another server that wakes up."""

import threading

from fastapi.testclient import TestClient

from aisre.foundation.app import create_app
from aisre.foundation.cases import work_on
from aisre.proof.fake_ai import FakeAI, good
from aisre.timeline.store import Store
from tests.step1.test_worker import until
from tests.step2.practice import alarm
from tests.step5.practice import rounds_for, verdict


def test_promise_17(settings):
    here, go_on = threading.Event(), threading.Event()
    ai = FakeAI([good(one) for one in (*rounds_for("INC-010"), verdict())])

    def slowly(question, seconds):
        here.set()
        assert go_on.wait(20)
        return ai(question, seconds)

    mac, live = settings, settings.model_copy(update={"k_service": "ai-sre"})
    address = settings.database_url.get_secret_value()
    with Store(address, server=live.server) as store:
        left_over = store.add_case(alarm("INC-001"))[0].number
        store.take_next()  # and then the live server went down
    with TestClient(create_app(mac, lambda case, store: work_on(case, store, mac, slowly)), base_url="https://testserver") as page:
        with Store(address, server=mac.server) as store:
            number = store.add_case(alarm("INC-010"))[0].number
            page.app.state.worker.ring()
            assert here.wait(20)
            with TestClient(create_app(live, lambda case, store: "stopped"), base_url="https://testserver"):  # somebody opens the live page
                until(lambda: store.case(left_over).state == "stopped")
                assert store.case(number).state == "working"
                go_on.set()
                until(lambda: store.case(number).state not in ("waiting", "working"), 30)
            assert store.case(number).state == "cause found" and store.reports(number)
            assert "server went down" in store.steps(left_over)[-1].text
