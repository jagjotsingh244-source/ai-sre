"""One fixed form for each thing. A wrong or missing field is refused, and nothing can be changed afterwards."""

from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints

LONGEST_TEXT = 5000


def _no_zero_character(text: str) -> str:
    if "\0" in text:
        raise ValueError("Postgres can't store a zero character")
    return text


Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=LONGEST_TEXT), AfterValidator(_no_zero_character)]
# Some tools send year 1 for "no time". That can't even be turned into UTC.
AlarmTime = Annotated[AwareDatetime, Field(ge=datetime(2000, 1, 1, tzinfo=UTC), lt=datetime(2100, 1, 1, tzinfo=UTC))]
Number = Annotated[int, Field(ge=1)]
Severity = Literal["P1", "P2", "P3", "P4"]
State = Literal["waiting", "working", "cause found", "can't tell", "checks failed", "stopped", "waiting for the AI"]
Family = Literal["config regression", "code regression", "wrong behaviour", "dependency down",
                 "degradation", "alert storm", "insufficient evidence"]
Certainty = Literal["proven", "not enough proof", "ruled out"]
Action = Literal["go back", "undo one change", "switch off", "wait for the vendor", "call someone"]


class Form(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False, serialize_by_alias=True)


class Alert(Form):
    service: Text
    symptom: Text
    started_at: AlarmTime
    severity: Severity
    # The rest is what monitoring or the support desk may send along.
    fired_at: AlarmTime | None = None
    value: float | None = None
    metric: Text | None = None
    threshold: float | None = None
    for_: Text | None = Field(None, alias="for")
    runbook: Text | None = None
    alert_id: Text | None = None
    rule: Text | None = None
    source: Text | None = None
    team: Text | None = None
    environment: Text | None = None
    dashboard: Text | None = None
    ticket_id: Text | None = None
    reporter: Text | None = None
    text: Text | None = None


class Alarm(Form):
    # The pattern also keeps tricks like ../ out, because this names a folder later.
    incident: Annotated[str, StringConstraints(pattern=r"^INC-[0-9]{3}$")]
    received_at: AlarmTime | None = None
    alerts: list[Alert] = Field(min_length=1, max_length=100)

    @property
    def of_our_shop(self) -> bool:
        """The alarms of our own running practice shop have the numbers from INC-900 on. The recorded incidents are below."""
        return self.incident >= "INC-900"


class Judged(Form):
    """One kind of text from the records, and whether the AI may read it. In doubt, it may not."""
    text: Text  # one text of this kind, as the AI would have seen it
    where: Text  # such as logs.jsonl:1767, or alarm 3
    allowed: bool
    why: Text
    model: Text | None = None  # who said so. None: nobody could


class Case(Form):
    number: Number
    alarm: Alarm
    state: State
    created_at: AwareDatetime
    frozen_at: AwareDatetime | None = None
    live_version: Text | None = None
    server: Text | None = None  # added in step 13: which server works on it
    # What it used up so far. Added up from its steps.
    ai_calls: int = Field(0, ge=0)
    seconds: float = Field(0, ge=0)
    usd: float = Field(0, ge=0)


class Joined(Form):
    """An alarm that belongs to a case another one had opened."""
    number: Number
    alert: Alert
    why: Text  # the rule that joined it
    late: bool  # the work had begun, so nobody looked at it there
    own_case: Number | None = None  # it was looked at there, and got its own case afterwards


class Answer(Form):
    """What a tool gives back: a few rows, the total, and where it looked. A receipt gets made from it."""
    tool: Text
    question: Text
    file: Text
    sources: list[Text]
    fields: list[Text]
    data_from: AwareDatetime
    data_to: AwareDatetime
    value: float | Text | None = None
    total: int = Field(ge=0)
    rows: list[dict[str, Any]]
    notes: list[Text]


class Receipt(Form):
    number: Number
    case: Number
    run: Number
    tool: Text
    question: Text
    sources: list[Text] = Field(min_length=1)
    fields: list[Text]
    value: float | Text | None
    normal: float | Text | None
    file: Text
    lines: list[Number]
    data_from: AwareDatetime
    data_to: AwareDatetime
    read_at: AwareDatetime
    # Added in step 3. Older receipts don't have them, so they may be empty.
    asked: dict[str, Any] = {}  # exactly what the tool was asked, so it can be asked again
    notes: list[Text] = []


class Claim(Form):
    text: Text
    receipts: list[Number] = Field(min_length=1)  # no receipt, no claim


class Cause(Form):
    sentence: Text
    family: Family
    change: Text | None
    receipts_for: list[Number]
    receipts_against: list[Number]
    certainty: Certainty
    link_only_in_code: Text | None
    # Added in step 6
    explained: list[Claim] = []  # why the receipts against it don't clear it
    why: Text | None = None  # why it's that sure, counted by code
    # Added in step 7, for many alarms with several problems
    separate: bool = False  # a problem of its own next to the first one, not another idea about it
    alarms: list[Number] = []  # which alarms it explains
    fault_in: Text | None = None


class NextTo(Form):
    """One change next to what the errors are about."""
    change: Text
    author: Text
    what: Text  # what its author wrote about it
    touched: Text
    errors: Text
    way: Text  # "can reach", "no path" or "can't follow"
    receipts: list[Number]


class FirstAction(Form):
    kind: Action
    target: Text | None = None
    check_before: list[Text]


class CrossedOut(Form):
    """What a check refused, and why. It's shown, never hidden."""
    text: Text
    why: Text


class CheckResult(Form):
    """One check of the answer, and how it ended. Only "passed" and "doesn't fit this case" are good enough for "proven"."""
    name: Text
    ending: Literal["passed", "failed", "couldn't be done", "doesn't fit this case"]
    why: Text | None = None


class Report(Form):
    noticed: list[Claim]
    happened: list[Claim]
    how_bad: list[Claim]
    how_we_know: list[Claim]
    not_the_cause: list[Claim]
    not_checked: list[Text]
    first_action: FirstAction
    call: list[Text]
    warnings: list[Text]
    crossed_out: list[CrossedOut] = []  # added in step 5. If the checks failed, this is why. Else a single sentence fell, and the cause stands
    # Added in step 6
    missing: list[Text] = []  # why there isn't enough proof. If something is in here, it can't tell
    side_by_side: list[NextTo] = []
    checks: list[CheckResult] = []  # added in step 9


class Step(Form):
    case: Number
    number: Number
    kind: Text
    at: AwareDatetime
    seconds: float = Field(ge=0)
    tokens: int = Field(ge=0)
    usd: float = Field(ge=0)
    # Added in step 3: what the page shows. Older steps don't have them.
    text: Text | None = None
    receipt: Number | None = None  # the receipt this step made


class Tested(Form):
    """What the customers in the throwaway copy saw, with one version of the shop."""
    failed: int = Field(ge=0)
    customers: Number
    errors: list[Text]  # the kinds of errors they ran into
    tests: int = Field(ge=0)  # the shop's own tests
    tests_passed: bool
    seconds: float = Field(ge=0)


class GoesBack(Form):
    """A change that a fix takes back, and why it was made."""
    change: Text
    author: Text
    why: Text


class Fix(Form):
    """One exact change to the shop, tried on a copy. Nobody has carried it out."""
    kind: Literal["go back", "undo one change", "switch off", "undo the fix"]
    target: Text
    diff: Text  # the exact change, line by line
    for_version: Text  # the version it's made for
    result: Text  # git's name for the files after it. The same files always have the same name
    shop: Text
    goes_back: list[GoesBack]
    how_to_undo: Text
    before: Tested
    after: Tested
    rush: bool  # whether it took a rush of customers to see the failure
    fingerprint: Text
    undoes: Text | None = None  # added in step 12: the number of the fix that this one takes back


class Decision(Form):
    """What a person said about one fix, or what the Dispatcher did with it. They stand in one list, in their order."""
    what: Literal["first yes", "second yes", "no", "sent", "done", "was done already", "unknown", "refused"]
    who: Text
    at: AwareDatetime
    until: AwareDatetime | None = None  # a yes runs out
    fix: Text  # the fix's own number
    fingerprint: Text
    target: Text  # the shop it's for
    version: Text | None = None  # the one that was live then
    why: Text | None = None


class NotOffered(Form):
    what: Text
    why: Text


class Tried(Form):
    """What came out of the fix lab for one case."""
    fix: Fix | None
    not_offered: list[NotOffered]
    call: list[Text] = []  # who to call if no fix helps
    at: AwareDatetime
    seconds: float = Field(ge=0)


class Counted(Form):
    """One whole minute after a change, as real customers saw it. 0 checkouts: nobody counted it."""
    at: AwareDatetime
    checkouts: int = Field(ge=0)
    failed: int = Field(ge=0)
    middle_ms: int | None = None
    emails: int = Field(0, ge=0)
    emails_failed: int = Field(0, ge=0)
    good: bool


class Recovery(Form):
    """Did a change help? As long as nobody knows, there's no answer. Only one with an answer is saved."""
    fix: Text | None = None  # the number of the change
    since: AwareDatetime  # when it was made
    version: Text
    normal_ms: int | None
    minutes: list[Counted]
    good: int = Field(ge=0)  # good minutes in a row
    answer: Literal["fixed", "not fixed", "too few to tell"] | None
    why: Text | None
    at: AwareDatetime


# Added in step 13: what past cases teach

class AboutACase(Form):
    """What the owner said about a finished answer. Without this, nothing is remembered."""
    case: Number
    right: bool
    cause: Text | None = None  # the real one, if it was wrong
    at: AwareDatetime


class PastCase(Form):
    """What's remembered of a case after the owner's answer."""
    case: Number
    part: Text  # the first one that broke
    errors: dict[str, int]  # how often each kind of error came
    cause: Text
    family: Family | None
    tests: list[Text]  # what found it
    confirmed_at: AwareDatetime


class Hint(Form):
    """What to measure first, because old cases began in the same way. It has no number, so nobody can take it for a receipt."""
    cases: list[Number] = Field(min_length=1, max_length=3)
    why: Text
    causes: list[Text]
    first: list[Text]
