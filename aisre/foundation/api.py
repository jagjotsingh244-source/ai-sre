"""One API for all: the page and the terminal ask these same addresses, so they can't say different things."""

import json
import re
from collections.abc import Callable
from typing import Annotated, Any, Literal, NamedTuple

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi import Path as PathNumber
from fastapi.responses import StreamingResponse
from pydantic import Field, ValidationError

from aisre.approvals.approvals import WrongCode
from aisre.dashboard.doors import needs_passcode, read_up_to
from aisre.foundation.cases import open_desk
from aisre.foundation.forms import Alarm, Case, Form, Receipt
from aisre.foundation.privacy import hide
from aisre.foundation.refused import Refused
from aisre.gateway.money import spent, warning
from aisre.intake import storm
from aisre.intake.check import AlarmRefused, check_alarm
from aisre.lab.undoing import undo
from aisre.lab.words import in_words
from aisre.memory import right
from aisre.proof.scores import scores
from aisre.receipts.make import Receipts
from aisre.shop import client as practice_shop
from aisre.timeline.live import GOING_ON, Shelf, live
from aisre.timeline.live import replay as play_again
from aisre.timeline.saved import Saved, whole
from aisre.timeline.store import DatabaseDown

LONGEST_ALARM = 1_000_000  # bytes
NUMBER = re.compile(r"[0-9]{1,18}")  # what fits into the database

router = APIRouter(prefix="/api")


async def sent_alarm(request: Request) -> Any:
    body = await read_up_to(request, LONGEST_ALARM)
    if body is None:
        raise AlarmRefused(["this alarm is too long"])
    try:
        return json.loads(body)
    except (ValueError, RecursionError):
        raise AlarmRefused(["this isn't an alarm I can read"]) from None


class Found(NamedTuple):
    case: Case
    shelf: Shelf


def known(name: str, request: Request) -> Found:
    """A number is a case in the database. A name such as INC-010 is one of the saved ones, and needs no database."""
    state = request.app.state
    if (number := state.saved.number(name)) is not None:
        return Found(state.saved.case(number), state.saved)
    if NUMBER.fullmatch(name) and (case := state.store.case(int(name))):
        return Found(case, state.store)
    raise HTTPException(404, f"There's no case {name[:20]}")


def known_case(found: Found = Depends(known)) -> Case:
    return found.case


@router.post("/cases", status_code=201, dependencies=[Depends(needs_passcode)])
def send_an_alarm(request: Request, response: Response, sent: Any = Depends(sent_alarm)) -> dict:
    state = request.app.state
    taken = state.store.take_alarm(check_alarm(sent, state.settings), storm.why_together)
    if taken.new or taken.why and not taken.late:
        state.worker.ring()
    if not taken.new:
        response.status_code = 200
    return {"number": taken.case.number, "new": taken.new, **({"joined": {"why": taken.why, "late": taken.late}} if taken.why else {})}


@router.get("/cases")
def list_the_cases(request: Request) -> list[Case]:
    return request.app.state.store.cases()


@router.get("/cases/{name}")
def read_a_case(name: str, request: Request, found: Found = Depends(known)) -> dict:
    case, shelf = found
    if isinstance(shelf, Saved):
        return {**whole(shelf, case.number), "recorded": shelf.recorded(name), **shelf.repair(name)}
    tried = shelf.fix(case.number)
    return {**whole(shelf, case.number), "fix": tried and in_words(tried), "lab": None if tried else request.app.state.lab.doing(case), "approval": _approval(request, case), "recovery": request.app.state.recoveries.status(case.number),
            "memory": right.status(shelf, case), "alarms": storm.in_words(case, shelf.joined(case.number))}


@router.get("/cases/{name}/alarms")
def the_joined_alarms(found: Found = Depends(known)) -> dict:
    """Why each alarm belongs to this case. None if no alarm joined it."""
    case, shelf = found
    return {"alarms": None if isinstance(shelf, Saved) else storm.in_words(case, shelf.joined(case.number))}


@router.get("/saved")
def the_saved_cases(request: Request) -> list[dict]:
    """The nine practice incidents of one real run. Anybody can watch them again."""
    saved = request.app.state.saved
    return [_about(saved, name) for name in saved.names()]


@router.get("/repairs")
def the_saved_repairs(request: Request) -> list[dict]:
    """A real repair of the practice shop, with both yeses. Anybody can watch it. New ones only run on the owner's Mac."""
    saved = request.app.state.saved
    return [_about(saved, name) for name in saved.repairs()]


def _about(saved: Saved, name: str) -> dict:
    return {"name": name, "case": saved.case(saved.number(name)), "recorded": saved.recorded(name)}


@router.get("/scores")
def the_scoreboard() -> dict:
    """Every result, counted from the saved runs. It needs no database."""
    return scores()


def known_receipt(receipt: int, found: Found = Depends(known)) -> Receipt:
    case, shelf = found
    if one := next((one for one in shelf.receipts(case.number) if one.number == receipt), None):
        return one
    raise HTTPException(404, f"There's no receipt {receipt} in case {case.number}")


def desk_of(request: Request, found: Found = Depends(known)) -> Receipts:
    if isinstance(found.shelf, Saved) and found.shelf.lines(found.case.number, 1) is not None:
        raise HTTPException(409, "The records of this repair are only on its owner's Mac. So it can't be measured again here")
    try:
        return open_desk(found.case, request.app.state.settings)
    except Refused as no:
        raise HTTPException(409, str(no)) from None


@router.get("/cases/{name}/receipts/{receipt}")
def open_a_receipt(request: Request, one: Receipt = Depends(known_receipt), found: Found = Depends(known)) -> dict:
    """The receipt with the real lines it points to."""
    if isinstance(found.shelf, Saved) and (kept := found.shelf.lines(found.case.number, one.number)) is not None:
        return {"receipt": one, "lines": kept}
    desk = desk_of(request, found)
    try:
        return {"receipt": one, "lines": desk.lines(one)}
    except Refused as no:
        raise HTTPException(409, str(no)) from None


@router.post("/cases/{name}/receipts/{receipt}/again")
def measure_a_receipt_again(one: Receipt = Depends(known_receipt), desk: Receipts = Depends(desk_of)) -> dict:
    """Anybody may ask. It only reads, costs nothing and saves nothing."""
    result, fresh = desk.measured_again(one)
    return {"result": result, "value": hide(fresh.value) if fresh else None}


@router.get("/cases/{name}/live")
def watch_a_case(found: Found = Depends(known), after: Annotated[int, Query(ge=0)] = 0, replay: bool = False) -> StreamingResponse:
    """after: the last step the page already has. It gets the missed ones first, then the live ones. replay: a finished case once more, step by step."""
    case, shelf = found
    play = play_again if replay and case.state not in GOING_ON else live
    # no-transform and the second one: nobody on the way may collect the steps and send them in one go
    return StreamingResponse(play(shelf, case.number, after), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"})


@router.post("/cases/{name}/start", status_code=202, dependencies=[Depends(needs_passcode)])
def start_a_stopped_case_again(request: Request, found: Found = Depends(known)) -> dict:
    case, shelf = found
    if isinstance(shelf, Saved) or not request.app.state.store.start_again(case.number):
        raise HTTPException(409, "Only a stopped case can be started again")
    request.app.state.worker.ring()
    return {"number": case.number}


@router.get("/shop")
def how_the_practice_shop_is_doing(request: Request) -> dict:
    """Anybody may look. With the case that its alarm opened."""
    state = request.app.state
    seen = practice_shop.look(state.settings)
    case = None
    if seen.get("alarm"):
        try:
            case = state.store.case_of(Alarm.model_validate(seen["alarm"]))
        except DatabaseDown:
            pass
    return {**seen, "case": case and {"number": case.number, "state": case.state}}


# The two yeses

class SaidYes(Form):
    """One click is one yes. There's no way to send two."""
    yes: Literal[1, 2]
    code: str
    fingerprint: str
    version: str | None = None  # what the last look showed


class SaidNo(Form):
    fingerprint: str


def _approval(request: Request, case: Case) -> dict | None:
    said = request.app.state.approvals.status(case.number)
    if said and said["stage"] == "no" and (doing := request.app.state.lab.doing(case)):
        return said | {"says": [f"{doing}. Nothing was changed."]}
    return said


def own_case(found: Found = Depends(known)) -> Case:
    if isinstance(found.shelf, Saved):
        raise HTTPException(404, "A saved case can't be repaired")
    return found.case


async def _sent(request: Request) -> bytes:
    return await read_up_to(request, 2000) or b""


def _read[F: Form](form: type[F], sent: bytes) -> F:
    try:
        return form.model_validate_json(sent, strict=True)
    except ValidationError:  # its text would show the code
        raise HTTPException(422, "This can't be read") from None


@router.get("/cases/{name}/approval")
def how_the_yeses_stand(request: Request, case: Case = Depends(own_case)) -> dict | None:
    return _approval(request, case)


@router.get("/cases/{name}/recovery")
def did_it_help(request: Request, case: Case = Depends(own_case)) -> dict | None:
    return request.app.state.recoveries.status(case.number)


@router.post("/cases/{name}/undo", dependencies=[Depends(needs_passcode)])
def ask_for_an_undo(request: Request, case: Case = Depends(own_case)) -> dict:
    """It changes nothing. It's a new fix, and that one needs two new yeses."""
    return _clicked(lambda: undo(request.app.state.store, request.app.state.settings, case.number))


@router.post("/cases/{name}/yes", dependencies=[Depends(needs_passcode)])
def say_yes(request: Request, case: Case = Depends(own_case), sent: bytes = Depends(_sent)) -> dict:
    said = _read(SaidYes, sent)
    try:
        return _clicked(lambda: request.app.state.approvals.yes(case.number, said.yes, said.code, said.fingerprint, said.version or ""))
    except WrongCode as wrong:
        raise HTTPException(403, str(wrong)) from None


@router.post("/cases/{name}/no", dependencies=[Depends(needs_passcode)])
def say_no(request: Request, case: Case = Depends(own_case), sent: bytes = Depends(_sent)) -> dict:
    said = _read(SaidNo, sent)
    return _clicked(lambda: request.app.state.approvals.no(case.number, said.fingerprint))


@router.post("/cases/{name}/alarms/{joined}/own", status_code=201, dependencies=[Depends(needs_passcode)])
def give_an_alarm_its_own_case(joined: Annotated[int, PathNumber(ge=1, lt=10**18)], request: Request, case: Case = Depends(own_case)) -> dict:
    own = request.app.state.store.own_case(case.number, joined)
    if own is None:
        raise HTTPException(409, "This alarm isn't in this case any more")
    request.app.state.worker.ring()
    return {"number": own.number}


class SaidRight(Form):
    right: bool
    cause: str | None = Field(None, max_length=1000)  # the real one, if it was wrong


@router.post("/cases/{name}/right", dependencies=[Depends(needs_passcode)])
def say_if_it_was_right(request: Request, case: Case = Depends(own_case), sent: bytes = Depends(_sent)) -> dict:
    """Only after this it remembers the case."""
    said = _read(SaidRight, sent)
    return _clicked(lambda: right.say(request.app.state.store, case.number, said.right, said.cause))


def _clicked(click: Callable[[], None]) -> dict:
    try:
        click()
    except Refused as no:
        raise HTTPException(409, str(no)) from None
    return {}


@router.post("/shop/break/{failure}", status_code=202, dependencies=[Depends(needs_passcode)])
def break_our_practice_shop(failure: str, request: Request) -> dict:
    return _clicked(lambda: practice_shop.break_it(request.app.state.settings, failure))


@router.post("/shop/back", status_code=202, dependencies=[Depends(needs_passcode)])
def put_the_good_version_back(request: Request) -> dict:
    return _clicked(lambda: practice_shop.put_back(request.app.state.settings))


@router.get("/money")
def what_the_ai_has_cost(request: Request) -> dict:
    store, settings = request.app.state.store, request.app.state.settings
    today, project = spent(store, settings)
    return {"today": today, "project": project, "whole": settings.usd_for_project, "warning": warning(store, settings)}


@router.get("/practice-alarms")
def practice_alarms(request: Request) -> list[dict]:
    """The alarms that can be sent with one click."""
    folder = request.app.state.settings.incidents_folder
    return [hide(json.loads(file.read_text())) for file in sorted(folder.glob("INC-*/alert.json"))]
