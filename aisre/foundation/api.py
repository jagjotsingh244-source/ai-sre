"""One API for all: the page and the terminal ask these same addresses, so they can't say different things."""

import json
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import StreamingResponse

from aisre.dashboard.doors import needs_passcode, read_up_to
from aisre.foundation.cases import open_desk
from aisre.foundation.forms import Case, Receipt
from aisre.foundation.privacy import hide
from aisre.foundation.refused import Refused
from aisre.gateway.money import spent, warning
from aisre.intake.check import AlarmRefused, check_alarm
from aisre.receipts.make import Receipts
from aisre.timeline.live import live

LONGEST_ALARM = 1_000_000  # bytes

router = APIRouter(prefix="/api")


async def sent_alarm(request: Request) -> Any:
    body = await read_up_to(request, LONGEST_ALARM)
    if body is None:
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


def known_receipt(receipt: int, request: Request, case: Case = Depends(known_case)) -> Receipt:
    if found := next((one for one in request.app.state.store.receipts(case.number) if one.number == receipt), None):
        return found
    raise HTTPException(404, f"There's no receipt {receipt} in case {case.number}")


def desk_of(request: Request, case: Case = Depends(known_case)) -> Receipts:
    try:
        return open_desk(case, request.app.state.settings)
    except Refused as no:
        raise HTTPException(409, str(no)) from None


@router.get("/cases/{number}/receipts/{receipt}")
def open_a_receipt(one: Receipt = Depends(known_receipt), desk: Receipts = Depends(desk_of)) -> dict:
    """The receipt with the real lines it points to."""
    try:
        return {"receipt": one, "lines": desk.lines(one)}
    except Refused as no:
        raise HTTPException(409, str(no)) from None


@router.post("/cases/{number}/receipts/{receipt}/again")
def measure_a_receipt_again(one: Receipt = Depends(known_receipt), desk: Receipts = Depends(desk_of)) -> dict:
    """Anybody may ask. It only reads, costs nothing and saves nothing."""
    result, fresh = desk.measured_again(one)
    return {"result": result, "value": hide(fresh.value) if fresh else None}


@router.get("/cases/{number}/live")
def watch_a_case(request: Request, case: Case = Depends(known_case), after: Annotated[int, Query(ge=0)] = 0) -> StreamingResponse:
    """after: the last step the page already has. It gets the missed ones first, then the live ones."""
    # no-transform and the second one: nobody on the way may collect the steps and send them in one go
    return StreamingResponse(live(request.app.state.store, case.number, after), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"})


@router.post("/cases/{number}/start", status_code=202, dependencies=[Depends(needs_passcode)])
def start_a_stopped_case_again(request: Request, case: Case = Depends(known_case)) -> dict:
    if not request.app.state.store.start_again(case.number):
        raise HTTPException(409, "Only a stopped case can be started again")
    request.app.state.worker.ring()
    return {"number": case.number}


@router.get("/money")
def what_the_ai_has_cost(request: Request) -> dict:
    store, settings = request.app.state.store, request.app.state.settings
    today, project = spent(store, settings)
    return {"today": today, "day": settings.usd_per_day, "project": project, "whole": settings.usd_for_project, "warning": warning(store, settings)}


@router.get("/practice-alarms")
def practice_alarms(request: Request) -> list[dict]:
    """The alarms that can be sent with one click."""
    folder = request.app.state.settings.incidents_folder
    return [hide(json.loads(file.read_text())) for file in sorted(folder.glob("INC-*/alert.json"))]
