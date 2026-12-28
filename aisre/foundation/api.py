"""One API for all: the page and the terminal ask these same addresses, so they can't say different things."""

import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from aisre.dashboard.doors import needs_passcode
from aisre.foundation.forms import Case
from aisre.foundation.privacy import hide
from aisre.intake.check import AlarmRefused, check_alarm

INCIDENTS = Path(__file__).parents[2] / "environment" / "incidents"
LONGEST_ALARM = 1_000_000  # characters

router = APIRouter(prefix="/api")


async def sent_alarm(request: Request) -> Any:
    body = b""
    async for piece in request.stream():
        body += piece
        if len(body) > LONGEST_ALARM:
            raise AlarmRefused(["this alarm is too long"])
    try:
        return json.loads(body)
    except (ValueError, RecursionError):
        raise AlarmRefused(["this isn't an alarm I can read"]) from None


def known_case(number: int, request: Request) -> Case:
    if case := request.app.state.store.case(number):
        return case
    raise HTTPException(404, f"There's no case {number}")


@router.post("/cases", status_code=201, dependencies=[Depends(needs_passcode)])
def send_an_alarm(request: Request, response: Response, sent: Any = Depends(sent_alarm)) -> dict:
    state = request.app.state
    case, is_new = state.store.add_case(check_alarm(sent, state.settings))
    if is_new:
        state.worker.ring()
    else:
        response.status_code = 200
    return {"number": case.number, "new": is_new}


@router.get("/cases")
def list_the_cases(request: Request) -> list[Case]:
    return request.app.state.store.cases()


@router.get("/cases/{number}")
def read_a_case(request: Request, case: Case = Depends(known_case)) -> dict:
    store = request.app.state.store
    return {"case": case, "steps": store.steps(case.number), "receipts": store.receipts(case.number),
            "causes": store.causes(case.number), "reports": store.reports(case.number)}


@router.post("/cases/{number}/start", status_code=202, dependencies=[Depends(needs_passcode)])
def start_a_stopped_case_again(request: Request, case: Case = Depends(known_case)) -> dict:
    if not request.app.state.store.start_again(case.number):
        raise HTTPException(409, "Only a stopped case can be started again")
    request.app.state.worker.ring()
    return {"number": case.number}


@router.get("/practice-alarms")
def practice_alarms() -> list[dict]:
    """The alarms that can be sent with one click."""
    return [hide(json.loads(file.read_text())) for file in sorted(INCIDENTS.glob("INC-*/alert.json"))]
