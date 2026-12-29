"""Save every step: the only door to the database.

Everything goes through hide() on its way in, so personal data is never saved.
Steps, receipts, causes and reports can only be added. The database itself refuses anything else.
"""

import hashlib
import json
import threading
from collections.abc import Callable, Iterable, Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, NamedTuple

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool, PoolTimeout

from aisre.foundation.forms import LONGEST_TEXT, AboutACase, Alarm, Alert, Case, Cause, Decision, Form, Hint, Joined, Judged, PastCase, Receipt, Recovery, Report, State, Step, Tried
from aisre.foundation.privacy import hide
from aisre.foundation.settings import ON_THE_MAC

TABLES = (Path(__file__).parent / "tables.sql").read_text()
MADE_FROM = hashlib.sha256(TABLES.encode()).hexdigest()

CASE = """
    select c.number, c.alarm, c.state, c.created_at, c.frozen_at, c.live_version, c.server,
           s.ai_calls + o.ai_calls as ai_calls, s.seconds, s.usd + o.usd as usd
    from cases c,
         lateral (select count(*) filter (where tokens > 0 and kind <> 'judged') as ai_calls, coalesce(sum(seconds), 0) as seconds, coalesce(sum(usd), 0) as usd
                  from steps where case_number = c.number) s,
         lateral (select count(*) filter (where not small) as ai_calls, coalesce(sum(usd), 0) as usd
                  from open_questions where case_number = c.number) o {} order by c.number desc"""


STEP = 'case_number as "case", number, kind, at, seconds, tokens, usd, text, receipt'


# Steps that say how the case itself is doing
OPENED, AGAIN, WAITS, WENT_ON, JUDGED = "case opened", "started again", "waiting for the AI", "went on", "judged"


class Answered(NamedTuple):
    """What the AI filled in, and the step that saved it."""
    step: int
    form: dict[str, Any]


class Taken(NamedTuple):
    """Where an alarm went. why: it joined this case just now. late: the work there had begun already."""
    case: Case
    new: bool
    why: str | None = None
    late: bool = False


MOST_ALERTS = 100  # what the form of an alarm allows. A case with more couldn't be read any more
Fits = Callable[[Alert, Sequence[Alert]], Any]  # why an alarm belongs to a case: the smaller, the better, with a text. None: it doesn't


class DatabaseDown(Exception):
    def __init__(self) -> None:
        super().__init__("The database doesn't answer.")


def _form(form: Form) -> Jsonb:
    return Jsonb(hide(form.model_dump(mode="json"), LONGEST_TEXT))


def fingerprint(alarm: Alarm) -> str:
    """The same for the same alarm, also when it's sent later, in another order or with a newer value."""
    alerts = sorted([hide(a.service), hide(a.symptom), a.started_at.astimezone(UTC).isoformat(), a.severity] for a in alarm.alerts)
    return hashlib.sha256(json.dumps([alarm.incident, alerts]).encode()).hexdigest()


class Store:
    def __init__(self, address: str, wait_seconds: float = 8, server: str = ON_THE_MAC) -> None:
        """server: the name of whoever opens it. Two servers can share one database, and each works only on its own cases."""
        self._server = server
        # Neon sleeps after a quiet time and drops its connections. The check notices that and connects again.
        self._pool = ConnectionPool(
            address, min_size=0, max_size=5, timeout=wait_seconds, open=False,
            check=ConnectionPool.check_connection, kwargs={"row_factory": dict_row, "connect_timeout": 5},
        )
        self._tables_ready = False
        self._making_tables = threading.Lock()
        self._counting = threading.Lock()
        self.news = 0  # goes up with every change, so whoever watches only asks the database when there's something new

    def __enter__(self) -> "Store":
        self._pool.open()  # doesn't wait: the app also starts while the database is down
        return self

    def __exit__(self, *_: object) -> None:
        self._pool.close()

    @contextmanager
    def _database(self) -> Iterator[psycopg.Connection]:
        try:
            with self._pool.connection() as connection:
                with self._making_tables:
                    if not self._tables_ready:
                        connection.execute("select pg_advisory_xact_lock(1)")  # one server at a time
                        # Only if they changed. Else a second server would lock tables that the first one is working with
                        made = connection.execute("select obj_description(to_regclass('cases')) as mark").fetchone()["mark"]
                        if made != MADE_FROM:
                            connection.execute(TABLES)
                            connection.execute(f"comment on table cases is '{MADE_FROM}'")
                        connection.commit()
                        self._tables_ready = True
                yield connection
        except (psycopg.OperationalError, PoolTimeout) as error:
            raise DatabaseDown from error

    @contextmanager
    def _changing(self) -> Iterator[psycopg.Connection]:
        with self._database() as db:
            yield db
        with self._counting:  # only now is it saved, and others can see it
            self.news += 1

    # Cases

    def add_case(self, alarm: Alarm) -> tuple[Case, bool]:
        """Opens a case, or gives back the one this alarm already has, and says if it's new. The database decides."""
        with self._database() as db:
            return self._open(db, alarm)

    def _open(self, db: psycopg.Connection, alarm: Alarm) -> tuple[Case, bool]:
        mark = fingerprint(alarm)
        added = db.execute(
            """insert into cases (fingerprint, alarm, server) select %(mark)s, %(alarm)s, %(server)s
               where not exists (select from cases where fingerprint = %(mark)s)  -- so no case number is wasted
               on conflict (fingerprint) do nothing""",  # and this holds when two arrive together
            {"mark": mark, "alarm": _form(alarm), "server": self._server}).rowcount
        return Case.model_validate(db.execute(CASE.format("where c.fingerprint = %s"), [mark]).fetchone()), added == 1

    # Alarms that belong together

    def take_alarm(self, alarm: Alarm, fits: Fits) -> Taken:
        """The alarm joins a case of this server or opens one, before anything runs. Only one alarm of the same records at a time, whoever asks.
        Several in one message were put together by whoever sent them, so they open one case as they are."""
        mark = fingerprint(alarm)
        with self._changing() as db:
            db.execute("select pg_advisory_xact_lock(14, hashtext(%s))", [alarm.incident])
            if there := db.execute(CASE.format("where c.fingerprint = %(mark)s or c.number = (select case_number from joined where fingerprint = %(mark)s and own_case is null)"), {"mark": mark}).fetchone():
                return Taken(Case.model_validate(there), False)
            if len(alarm.alerts) > 1:
                return Taken(*self._open(db, alarm))
            [alert], found = alarm.alerts, []
            # Nobody can take one of these cases or finish it until this is saved
            rows = db.execute("select number, alarm, state, frozen_at from cases where server = %s and alarm->>'incident' = %s order by number for no key update", [self._server, alarm.incident]).fetchall()
            for row in rows:
                looked_at = Alarm.model_validate(row["alarm"]).alerts
                if any(fingerprint(alarm.model_copy(update={"alerts": [one]})) == mark for one in looked_at):  # it came in a message with others
                    return Taken(self._case(db, row["number"]), False)
                joined = db.execute("select alert, late, own_case from joined where case_number = %s", [row["number"]]).fetchall()
                gone = [Alert.model_validate(one["alert"]) for one in joined if one["own_case"]]
                belong = [one for one in looked_at if one not in gone] + [Alert.model_validate(one["alert"]) for one in joined if one["late"]]
                if reason := fits(alert, belong):
                    found.append((reason, row["number"], row["state"] != "waiting" or row["frozen_at"] is not None or len(looked_at) >= MOST_ALERTS))
            if not found:
                return Taken(*self._open(db, alarm))
            reason, number, late = min(found, key=lambda one: one[:2])
            db.execute("insert into joined (case_number, fingerprint, alert, why, late) values (%s, %s, %s, %s, %s)", [number, mark, _form(alert), hide(reason.text), late])
            if not late:
                db.execute("update cases set alarm = jsonb_set(alarm, '{alerts}', alarm->'alerts' || %s) where number = %s", [_form(alert), number])
            return Taken(self._case(db, number), False, reason.text, late)

    @staticmethod
    def _case(db: psycopg.Connection, number: int) -> Case:
        return Case.model_validate(db.execute(CASE.format("where c.number = %s"), [number]).fetchone())

    def joined(self, case: int) -> list[Joined]:
        with self._database() as db:
            return [Joined.model_validate(row) for row in db.execute("select number, alert, why, late, own_case from joined where case_number = %s order by number", [case])]

    def own_case(self, case: int, joined: int) -> Case | None:
        """Gives a joined alarm its own case. None if it isn't one of this case, or has its own already.
        If nobody looked at it yet, it moves out completely. Else the old case keeps it in its records: the answer there names its alarms by their number."""
        with self._changing() as db:
            incident = db.execute("select alarm->>'incident' as name from cases where number = %s", [case]).fetchone()
            if incident is None:
                return None
            db.execute("select pg_advisory_xact_lock(14, hashtext(%s))", [incident["name"]])
            old = db.execute("select alarm, state, frozen_at from cases where number = %s for no key update", [case]).fetchone()
            one = db.execute("select alert, late from joined where number = %s and case_number = %s and own_case is null", [joined, case]).fetchone()
            if one is None:
                return None
            whole = Alarm.model_validate(old["alarm"])
            alert, before = Alert.model_validate(one["alert"]), list(whole.alerts)
            own, _ = self._open(db, whole.model_copy(update={"alerts": [alert]}))
            if one["late"] or old["state"] == "waiting" and old["frozen_at"] is None:
                db.execute("delete from joined where number = %s", [joined])
                if not one["late"]:
                    before.remove(alert)
                    db.execute("update cases set alarm = %s where number = %s", [_form(whole.model_copy(update={"alerts": before})), case])
            else:
                db.execute("update joined set own_case = %s where number = %s", [own.number, joined])
            return own

    def case_of(self, alarm: Alarm) -> Case | None:
        """The case that this alarm opened."""
        with self._database() as db:
            row = db.execute(CASE.format("where c.fingerprint = %s"), [fingerprint(alarm)]).fetchone()
        return Case.model_validate(row) if row else None

    def case(self, number: int) -> Case | None:
        with self._database() as db:
            row = db.execute(CASE.format("where c.number = %s"), [number]).fetchone()
        return Case.model_validate(row) if row else None

    def cases(self) -> list[Case]:
        """All cases, the newest first."""
        with self._database() as db:
            return [Case.model_validate(row) for row in db.execute(CASE.format(""))]

    def set_state(self, number: int, state: State) -> None:
        with self._changing() as db:
            db.execute("update cases set state = %s where number = %s", [state, number])

    def set_clock(self, number: int, frozen_at: datetime, live_version: str | None) -> None:
        with self._changing() as db:
            db.execute("update cases set frozen_at = %s, live_version = %s where number = %s", [frozen_at, live_version, number])

    def take_next(self, now: datetime | None = None) -> Case | None:
        """The most urgent waiting case of this server, which is now being worked on. Equal ones in the order they came. A case that waits for the AI counts once its time is up.
        Two workers never get the same one: the database locks the row, and whoever comes second skips it."""
        with self._changing() as db:
            row = db.execute(
                """update cases set state = 'working', wake_at = null where number =
                   (select number from cases where server = %s and (state = 'waiting' or (state = 'waiting for the AI' and wake_at <= coalesce(%s, now())))
                    order by (select min(one->>'severity') from jsonb_array_elements(alarm->'alerts') one), number limit 1 for update skip locked)
                   returning number""", [self._server, now]).fetchone()
            taken = db.execute(CASE.format("where c.number = %s"), [row["number"]]).fetchone() if row else None
        try:
            return Case.model_validate(taken) if taken else None
        except ValueError:  # it can't be read, so it's not in the way of the others
            self.add_step(taken["number"], "stopped", 0, text="Stopped, because the saved case can't be read any more. Nothing was measured")
            self.set_state(taken["number"], "stopped")
            raise

    def next_wake(self) -> float | None:
        """In how many seconds the next case that waits for the AI tries again. None if there's none."""
        with self._database() as db:
            left = db.execute("select extract(epoch from min(wake_at) - now()) as left from cases where state = 'waiting for the AI' and server = %s", [self._server]).fetchone()["left"]
        return None if left is None else max(0.0, float(left))

    def cut_off(self, goes_on: int = 0, only: int | None = None) -> None:
        """A case of this server that still says "working" when it starts was cut off. It never spins forever. Another server's case may be running right now.
        goes_on: how often a case may go on by itself. 0: it's stopped, and waits for "Try again". only: just this case."""
        with self._changing() as db:
            for row in db.execute("select number from cases where state = 'working' and server = %(server)s and (%(only)s::bigint is null or number = %(only)s) for update", {"only": only, "server": self._server}).fetchall():
                number, state = row["number"], "waiting" if goes_on else "stopped"
                kinds = [one["kind"] for one in db.execute("select kind from steps where case_number = %s order by number", [number])]
                run = kinds[max((place for place, kind in enumerate(kinds) if kind in (OPENED, AGAIN)), default=0):]
                if goes_on and run and run[-1] == "stopped":  # it had already ended
                    state = "stopped"
                elif goes_on and run and run.count(WENT_ON) >= goes_on:
                    self._add_step(db, number, "stopped", 0, text=f"The server went down {goes_on + 1} times while it worked on this case, so it doesn't go on by itself. What's measured is saved")
                    state = "stopped"
                elif goes_on and run:
                    self._add_step(db, number, WENT_ON, 0, text=f"Went on at step {len(kinds) + 1} after a restart. The server had stopped. "
                                   + (f"Steps 1 to {len(kinds)} were" if len(kinds) > 1 else "Step 1 was") + " saved, so nothing was measured or paid twice")
                elif not goes_on:
                    self._add_step(db, number, "stopped", 0, text="The server went down while it worked on this case, so it stopped. What's measured is saved")
                db.execute("update cases set state = %s where number = %s", [state, number])

    def wait_for_ai(self, case: int, text: str, wake_at: datetime) -> None:
        """The case sleeps, and its place is free for another one."""
        with self._changing() as db:
            self._add_step(db, case, WAITS, 0, text=text)
            db.execute("update cases set state = 'waiting for the AI', wake_at = %s where number = %s", [wake_at, case])

    def start_again(self, number: int) -> bool:
        """Puts a stopped case back in line. False if it isn't stopped. Nobody works on it, so whoever got the click takes it over."""
        with self._changing() as db:
            return db.execute("update cases set state = 'waiting', server = %s where number = %s and state = 'stopped'", [self._server, number]).rowcount == 1

    def stop_for_a_fault(self, number: int, error: Exception) -> None:
        """Whatever nobody thought of. Only the kind of fault is said: its own text could hold a customer's data."""
        self.add_step(number, "stopped", 0, text=f"Stopped because of a fault in our own code ({type(error).__name__}). So there's no answer. Everything that was measured is saved")

    # Steps

    def add_step(self, case: int, kind: str, seconds: float, tokens: int = 0, usd: float = 0, text: str | None = None, *,
                 closes: int | None = None, answer: tuple[str, Form] | None = None, judged: Iterable[Judged] = ()) -> Step:
        """closes: the open question that this step answers, so its real cost replaces the most it could cost.
        answer: the job, and what the AI filled in. judged: what the gate decided. All of it is saved together, or nothing."""
        with self._changing() as db:
            step = self._add_step(db, case, kind, seconds, tokens, usd, text)
            if closes is not None:
                db.execute("delete from open_questions where number = %s", [closes])
            if answer:
                form = hide({"job": answer[0], "form": answer[1].model_dump(mode="json")}, LONGEST_TEXT)
                db.execute("insert into papers values (%s, 'answer', %s, %s)", [case, step.number, Jsonb(form)])
            for one in judged:
                self._add_paper(db, case, "judged", one)
            return step

    # Questions to the AI. Each one is counted before it's asked, so a crash can't lose what it cost

    def open_question(self, case: int, tokens: int, usd: float, small: bool = False) -> int:
        with self._changing() as db:
            return db.execute("insert into open_questions (case_number, tokens, usd, small) values (%s, %s, %s, %s) returning number", [case, tokens, usd, small]).fetchone()["number"]

    def close_left_over(self, case: int) -> None:
        """Questions that were out when the server went down. Nobody will ever get their answers."""
        with self._changing() as db:
            for one in db.execute("delete from open_questions where case_number = %s returning tokens, usd, small", [case]).fetchall():
                self._add_step(db, case, JUDGED if one["small"] else "no answer", 0, one["tokens"], one["usd"],
                               text="The server stopped in the middle of a question. It may still cost something, so the most it could cost is counted")

    def answers(self, case: int, job: str) -> list[Answered]:
        """What the AI already answered in this case, in its order."""
        with self._database() as db:
            rows = db.execute("select number, form from papers where case_number = %s and kind = 'answer' and form->>'job' = %s order by number", [case, job])
            return [Answered(row["number"], row["form"]["form"]) for row in rows]

    def spent(self) -> tuple[float, float]:
        """In dollars: today, in UTC, and all together. With the questions that are out right now."""
        with self._database() as db:
            row = db.execute("""select coalesce(sum(usd) filter (where (at at time zone 'UTC')::date = (now() at time zone 'UTC')::date), 0) as today, coalesce(sum(usd), 0) as whole
                                from (select at, usd from steps union all select at, usd from open_questions) used""").fetchone()
        return row["today"], row["whole"]

    @staticmethod
    def _add_step(db: psycopg.Connection, case: int, kind: str, seconds: float, tokens: int = 0, usd: float = 0,
                  text: str | None = None, receipt: int | None = None) -> Step:
        row = db.execute(
            f"""insert into steps (case_number, number, kind, seconds, tokens, usd, text, receipt)
                select %(case)s, coalesce(max(number), 0) + 1, %(kind)s, %(seconds)s, %(tokens)s, %(usd)s, %(text)s, %(receipt)s
                from steps where case_number = %(case)s
                returning {STEP}""",
            {"case": case, "kind": hide(kind), "seconds": seconds, "tokens": tokens, "usd": usd, "text": hide(text, LONGEST_TEXT), "receipt": receipt},
        ).fetchone()
        return Step.model_validate(row)

    def add_measured(self, receipt: Receipt, seconds: float) -> Step:
        """A receipt and the step that made it: both or none. So nobody ever sees a step whose receipt is missing."""
        with self._changing() as db:
            self._add_receipt(db, receipt)
            return self._add_step(db, receipt.case, "measured", seconds, receipt=receipt.number)

    def steps(self, case: int, after: int = 0) -> list[Step]:
        with self._database() as db:
            rows = db.execute(f"select {STEP} from steps where case_number = %s and number > %s order by number", [case, after])
            return [Step.model_validate(row) for row in rows]

    # Receipts, causes and reports

    def add_receipt(self, receipt: Receipt) -> None:
        with self._changing() as db:
            self._add_receipt(db, receipt)

    @staticmethod
    def _add_receipt(db: psycopg.Connection, receipt: Receipt) -> None:
        db.execute("insert into papers values (%s, 'receipt', %s, %s)", [receipt.case, receipt.number, _form(receipt)])

    def add_cause(self, case: int, cause: Cause) -> None:
        self._add_next(case, "cause", cause)

    def add_report(self, case: int, report: Report) -> None:
        self._add_next(case, "report", report)

    def finish(self, case: int, causes: Iterable[Cause], report: Report, state: State) -> None:
        """The answer and the end of the case, together. So a crash never leaves half an answer, or two."""
        with self._changing() as db:
            for cause in causes:
                self._add_paper(db, case, "cause", cause)
            self._add_paper(db, case, "report", report)
            self._add_step(db, case, "report ready", 0, text="Report ready")
            db.execute("update cases set state = %s where number = %s", [state, case])

    def _add_next(self, case: int, kind: str, form: Form) -> None:
        with self._database() as db:
            self._add_paper(db, case, kind, form)

    @staticmethod
    def _add_paper(db: psycopg.Connection, case: int, kind: str, form: Form) -> None:
        db.execute(
            """insert into papers select %(case)s, %(kind)s, coalesce(max(number), 0) + 1, %(form)s
               from papers where case_number = %(case)s and kind = %(kind)s""",
            {"case": case, "kind": kind, "form": _form(form)})

    def receipts(self, case: int) -> list[Receipt]:
        return self._papers(case, "receipt", Receipt)

    def causes(self, case: int) -> list[Cause]:
        return self._papers(case, "cause", Cause)

    def reports(self, case: int) -> list[Report]:
        return self._papers(case, "report", Report)

    def add_fix(self, case: int, tried: Tried) -> None:
        with self._changing() as db:
            self._add_paper(db, case, "fix", tried)

    def fix(self, case: int) -> Tried | None:
        """What the lab found out last. None: it hasn't tried yet."""
        return next(reversed(self.fixes(case)), None)

    def fixes(self, case: int) -> list[Tried]:
        return self._papers(case, "fix", Tried)

    def add_decision(self, case: int, decision: Decision) -> None:
        with self._changing() as db:
            self._add_paper(db, case, "decision", decision)

    def decisions(self, case: int) -> list[Decision]:
        """Every yes and no, and what the Dispatcher did, in their order."""
        return self._papers(case, "decision", Decision)

    def add_recovery(self, case: int, said: Recovery) -> None:
        with self._changing() as db:
            self._add_paper(db, case, "recovery", said)

    def recoveries(self, case: int) -> list[Recovery]:
        """Whether each change helped. Only the ones with an answer."""
        return self._papers(case, "recovery", Recovery)

    def not_judged_yet(self) -> list[int]:
        """Cases with a change that nobody knows yet whether it helped."""
        with self._database() as db:
            rows = db.execute("""select distinct case_number from papers p where kind = 'decision' and form->>'what' in ('done', 'was done already')
                                 and not exists (select from papers r where r.case_number = p.case_number and r.kind = 'recovery' and r.form->>'fix' = p.form->>'fix') order by 1""")
            return [row["case_number"] for row in rows]

    def with_something_to_do(self) -> list[int]:
        """Cases whose last word is a second yes, or a change that nobody knows the end of. Also from before a restart."""
        with self._database() as db:
            rows = db.execute("""select case_number from papers p where kind = 'decision' and form->>'what' in ('second yes', 'sent', 'unknown')
                                 and not exists (select from papers later where later.case_number = p.case_number and later.kind = 'decision' and later.number > p.number) order by 1""")
            return [row["case_number"] for row in rows]

    def without_a_fix(self) -> list[Case]:
        """Cases of our practice shop that found their cause, and that the lab hasn't tried yet. Or whose last fix got a no."""
        with self._database() as db:
            rows = db.execute(CASE.format("""where c.state = 'cause found' and c.alarm->>'incident' >= 'INC-900'
                                             and not exists (select from papers p where case_number = c.number and kind = 'fix'
                                                             and number = (select max(number) from papers where case_number = c.number and kind = 'fix')
                                                             and (p.form->'fix'->>'undoes' is not null
                                                                  or not exists (select from papers where case_number = c.number and kind = 'decision' and form->>'what' = 'no'
                                                                                 and form->>'fingerprint' = p.form->'fix'->>'fingerprint')))"""))
            return [Case.model_validate(row) for row in rows]

    def judged(self, case: int) -> list[Judged]:
        """Every text the gate looked at. If it looked at one twice, the last time counts."""
        return list({(one.where, one.text): one for one in self._papers(case, "judged", Judged)}.values())

    # What past cases teach

    def add_answer(self, answer: AboutACase, past: PastCase | None) -> None:
        """What the owner said, and what's remembered because of it. Together, or nothing."""
        with self._changing() as db:
            db.execute("insert into memory (case_number, kind, form, past) values (%s, 'answer', %s, %s)", [answer.case, _form(answer), past and _form(past)])

    def answers_about(self, case: int) -> list[AboutACase]:
        with self._database() as db:
            return [AboutACase.model_validate(row["form"]) for row in db.execute("select form from memory where case_number = %s and kind = 'answer' order by number", [case])]

    def _newest_past(self) -> list[PastCase]:
        """Only the newest answer about each case counts. If that one changed later, the older one doesn't come back."""
        with self._database() as db:
            rows = db.execute("select past from (select distinct on (case_number) past from memory where kind = 'answer' order by case_number, number desc) newest where past is not null").fetchall()
        return [PastCase.model_validate(row["past"]) for row in rows]

    def past_case(self, case: int) -> PastCase | None:
        return next((one for one in self._newest_past() if one.case == case), None)

    def past_cases(self, before: datetime) -> list[PastCase]:
        """What the owner had confirmed before that moment. Anything later didn't exist yet for a case from then."""
        return [one for one in self._newest_past() if one.confirmed_at < before]

    def add_hint(self, case: int, kind: str, hint: Hint, text: str) -> None:
        with self._changing() as db:
            db.execute("insert into memory (case_number, kind, form) values (%s, 'hint', %s)", [case, _form(hint)])
            self._add_step(db, case, kind, 0, text=text)

    def hint(self, case: int) -> Hint | None:
        with self._database() as db:
            row = db.execute("select form from memory where case_number = %s and kind = 'hint' order by number desc limit 1", [case]).fetchone()
        return Hint.model_validate(row["form"]) if row else None

    def _papers[F: Form](self, case: int, kind: str, form: type[F]) -> list[F]:
        with self._database() as db:
            rows = db.execute("select form from papers where case_number = %s and kind = %s order by number", [case, kind])
            return [form.model_validate(row["form"]) for row in rows]
