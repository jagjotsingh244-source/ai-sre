"""Save every step: the only door to the database.

Everything goes through hide() on its way in, so personal data is never saved.
Steps, receipts, causes and reports can only be added. The database itself refuses anything else.
"""

import hashlib
import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool, PoolTimeout

from aisre.foundation.forms import LONGEST_TEXT, Alarm, Case, Cause, Form, Receipt, Report, State, Step
from aisre.foundation.privacy import hide

TABLES = (Path(__file__).parent / "tables.sql").read_text()

CASE = """
    select c.number, c.alarm, c.state, c.created_at, c.frozen_at, c.live_version,
           count(s.number) filter (where s.tokens > 0) as ai_calls,
           coalesce(sum(s.seconds), 0) as seconds, coalesce(sum(s.usd), 0) as usd
    from cases c left join steps s on s.case_number = c.number {} group by c.number order by c.number desc"""


STEP = 'case_number as "case", number, kind, at, seconds, tokens, usd, text, receipt'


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
    def __init__(self, address: str, wait_seconds: float = 8) -> None:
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
                        connection.execute(TABLES)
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
        mark = fingerprint(alarm)
        with self._database() as db:
            added = db.execute(
                """insert into cases (fingerprint, alarm) select %(mark)s, %(alarm)s
                   where not exists (select from cases where fingerprint = %(mark)s)  -- so no case number is wasted
                   on conflict (fingerprint) do nothing""",  # and this holds when two arrive together
                {"mark": mark, "alarm": _form(alarm)}).rowcount
            row = db.execute(CASE.format("where c.fingerprint = %s"), [mark]).fetchone()
        return Case.model_validate(row), added == 1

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

    def take_next(self) -> Case | None:
        """The oldest waiting case, which is now being worked on."""
        with self._changing() as db:
            row = db.execute(
                """update cases set state = 'working' where number =
                   (select number from cases where state = 'waiting' order by number limit 1 for update skip locked)
                   returning number""").fetchone()
        return self.case(row["number"]) if row else None

    def stop_cut_off(self) -> None:
        """A case that still says "working" when the server starts was cut off. It never spins forever."""
        # ponytail: right for one server. With two, a case needs to say who works on it
        with self._changing() as db:
            db.execute("update cases set state = 'stopped' where state = 'working'")

    def start_again(self, number: int) -> bool:
        """Puts a stopped case back in line. False if it isn't stopped."""
        with self._changing() as db:
            return db.execute("update cases set state = 'waiting' where number = %s and state = 'stopped'", [number]).rowcount == 1

    # Steps

    def add_step(self, case: int, kind: str, seconds: float, tokens: int = 0, usd: float = 0, text: str | None = None) -> Step:
        with self._changing() as db:
            return self._add_step(db, case, kind, seconds, tokens, usd, text)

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

    def _add_next(self, case: int, kind: str, form: Form) -> None:
        with self._database() as db:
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

    def _papers[F: Form](self, case: int, kind: str, form: type[F]) -> list[F]:
        with self._database() as db:
            rows = db.execute("select form from papers where case_number = %s and kind = %s order by number", [case, kind])
            return [form.model_validate(row["form"]) for row in rows]
