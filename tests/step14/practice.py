"""The alarms of a practice incident, each one alone, as monitoring sends them."""

import random
from datetime import datetime, timedelta

from aisre.foundation.forms import Alarm
from aisre.intake.storm import why_together
from tests.step1 import examples
from tests.step2.practice import alarm


def one_by_one(name, shuffled=None):
    """In the order they fired. shuffled: any order inside the same minute."""
    whole = alarm(name)
    alerts = sorted(whole.alerts, key=lambda one: one.fired_at or one.started_at)
    if shuffled is not None:
        dice = random.Random(shuffled)
        alerts = sorted(alerts, key=lambda one: ((one.fired_at or one.started_at).replace(second=0), dice.random()))
    return [whole.model_copy(update={"alerts": [one]}) for one in alerts]


def made_up(service="checkout", began=0, severity="P1", symptom="5xx error rate above 5%", incident="INC-900"):
    """began: seconds after 10:00."""
    at = datetime.fromisoformat(examples.NOW) + timedelta(seconds=began)
    return Alarm.model_validate({"incident": incident, "alerts": [{"service": service, "symptom": symptom, "started_at": at.isoformat(), "severity": severity}]})


def take(store, one):
    return store.take_alarm(one, why_together)
