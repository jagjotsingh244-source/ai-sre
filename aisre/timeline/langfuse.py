"""Send time and cost: every step's seconds, tokens and cost go to Langfuse once the case is done.

It's only a copy. The case is saved before, and it never waits for this. So if Langfuse is down, nothing else notices.
There's no Langfuse package here: it takes the open format OTLP as plain JSON.
"""

import json
import logging
import secrets
import threading
import urllib.request
from collections.abc import Callable, Sequence
from datetime import datetime, timedelta
from typing import Any

from aisre.foundation.forms import Case, Step
from aisre.foundation.privacy import hide
from aisre.foundation.settings import Settings

LONGEST_WAIT = 10.0  # seconds
Copy = Callable[[Case, Sequence[Step]], None]


def _nano(at: datetime) -> str:
    return str(round(at.timestamp() * 1_000_000) * 1000)


def _span(trace: str, name: str, start: datetime, end: datetime, parent: str | None, **told: str) -> dict[str, Any]:
    return {"traceId": trace, "spanId": secrets.token_hex(8), **({"parentSpanId": parent} if parent else {}), "name": name, "kind": 1,
            "startTimeUnixNano": _nano(start), "endTimeUnixNano": _nano(end),
            "attributes": [{"key": f"langfuse.{key}", "value": {"stringValue": value}} for key, value in told.items()]}


def form_for_langfuse(case: Case, steps: Sequence[Step], model: str) -> dict[str, Any]:
    """The case as one trace, with one span for each step. A step is saved when it ends, so its start is its seconds earlier."""
    trace, name = secrets.token_hex(16), f"{case.alarm.incident}, case {case.number}"
    begins = [step.at - timedelta(seconds=step.seconds) for step in steps]
    whole = _span(trace, name, min(begins), max(step.at for step in steps), None, **{"trace.name": name, "observation.type": "agent", "observation.output": case.state})
    spans = [whole]
    for step, begin in zip(steps, begins, strict=True):
        told = {"trace.name": name, "observation.type": "generation" if step.tokens else "tool" if step.receipt else "span",
                "observation.output": step.text or f"R{step.receipt}"}
        if step.tokens:
            told |= {"observation.model.name": model, "observation.usage_details": json.dumps({"total": step.tokens}), "observation.cost_details": json.dumps({"total": step.usd})}
        spans.append(_span(trace, step.kind, begin, step.at, whole["spanId"], **told))
    # Hidden once more, although the steps are saved that way: whatever leaves the server goes through this
    return hide({"resourceSpans": [{"resource": {"attributes": [{"key": "service.name", "value": {"stringValue": "ai-sre"}}]},
                                    "scopeSpans": [{"scope": {"name": "aisre"}, "spans": spans}]}]})


def sender(settings: Settings) -> Copy | None:
    """None without the keys. Then nothing is sent."""
    key, project = settings.langfuse_secret_key.get_secret_value() if settings.langfuse_secret_key else "", settings.langfuse_project_id
    if not key or not project:
        return None

    def send(case: Case, steps: Sequence[Step]) -> None:
        try:
            request = urllib.request.Request(
                f"{settings.langfuse_host.rstrip('/')}/api/public/otel/v1/traces", json.dumps(form_for_langfuse(case, steps, settings.ai_model)).encode(),
                {"Content-Type": "application/json", "Authorization": f"Bearer {key}", "langfuse-project-id": project, "x-langfuse-ingestion-version": "4"})
            urllib.request.urlopen(request, timeout=LONGEST_WAIT).close()
        except Exception as error:  # whatever it is, a copy may never stop a case. Only the kind of error is written down
            code = getattr(error, "code", "")
            logging.getLogger(__name__).warning("Langfuse didn't take case %s: %s %s. The case is safe", case.number, type(error).__name__, code)

    return lambda case, steps: threading.Thread(target=send, args=(case, steps), daemon=True, name="copies to Langfuse").start()
