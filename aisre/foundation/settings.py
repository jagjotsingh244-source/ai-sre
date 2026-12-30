"""One place for settings: every limit, model and key is read here and nowhere else."""

from pathlib import Path

from pydantic import Field, SecretStr, ValidationError, ValidationInfo, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


ENVIRONMENT = Path(__file__).parents[2] / "environment"
PRACTICE_SHOP = Path(__file__).parents[3] / "pinecart-live"  # the only system that may ever be changed or broken
ON_THE_MAC, ONLINE = "the owner's Mac", "the live server"  # two servers that share one database
LIVE_LINK = "https://ai-sre-736055374166.asia-south1.run.app"


class SettingsProblem(SystemExit):
    """Stops the app at the start, and says which setting is the problem."""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(frozen=True, extra="ignore")

    # Keys. They come from .env or the server's settings, and never leave the server.
    # The passcode is long because the door is public and anybody may guess.
    passcode: SecretStr = Field(min_length=12, max_length=200)
    database_url: SecretStr = Field(min_length=1)

    # The owner's own code for the two yeses. Without it nobody can say yes, and nothing can be repaired
    approval_code: SecretStr | None = Field(None, min_length=8, max_length=200)

    @field_validator("approval_code", mode="before")
    @classmethod
    def _not_filled_in_yet(cls, code: object) -> object:
        return code or None

    @field_validator("approval_code")
    @classmethod
    def _its_own_code(cls, code: SecretStr | None, others: ValidationInfo) -> SecretStr | None:
        if code and code == others.data.get("passcode"):
            raise ValueError("it can't be the same as the passcode")
        return code

    # The practice records and the shop. The app only ever reads them
    incidents_folder: Path = ENVIRONMENT / "incidents"
    shop_folder: Path = ENVIRONMENT / "shop"
    team_file: Path = ENVIRONMENT / "team.json"
    guides_folder: Path = ENVIRONMENT / "runbooks"
    # Checked by a person, one by one. payment-errors.md isn't in here on purpose: it's outdated
    trusted_guides: frozenset[str] = frozenset({
        "cardproc-outage.md", "checkout-errors.md", "database.md", "deploys-and-rollback.md",
        "escalation.md", "notifications.md", "observability.md",
    })

    # Our own practice shop. It only runs on your Mac. None: this server has none, so nobody can break it here
    practice_shop: Path | None = None
    practice_shop_door: str = "http://127.0.0.1:8070"
    look_at_shop_every: float = 2  # seconds

    # The two yeses
    approver: str = "The owner"
    yes_minutes: int = 30
    seconds_between_yeses: int = 60

    # The fix lab: a throwaway copy of the shop in a container
    lab_image: str = "python:3.12-slim"
    lab_seconds: int = 180  # for one version
    lab_customers: int = 60
    lab_rush_customers: int = 300  # only if the 60 didn't show the failure: some only come when it's busy
    lab_rush_per_second: float = 25

    # The AI
    google_project: str = "pinecart-ai-sre"
    ai_model: str = "gemini-4-hydrogen"
    ai_thinking: str = "medium"
    ai_less_thinking: str = "low"  # for the judge of a storm, and after an answer that was cut off. On INC-008 medium used up all 8,000 tokens and wrote nothing
    ai_models: dict[str, str] = {"gate": "gemini-3.5-flash-lite"}  # another model for one job, such as {"judge": "..."}. It needs a price below
    k_service: str | None = None  # Cloud Run sets this. So it's there on the live server, and nowhere else
    server_name: str | None = None  # only needed if a second Mac ever shares the database

    # One case
    case_seconds: int = 180
    investigate_seconds: int = 120
    cases_at_once: int = 2
    restarts_per_case: int = 3  # a case that brings the server down again and again is stopped
    tool_seconds: float | None = 10  # then the tool's process is really stopped. None: the tools run inside the server, without a limit
    picked_tests_per_case: int = 10
    # Kept back from the investigation, so there's always a judge: two full answers, and one more call if one is broken. On INC-003 two cost $0.101
    judge_calls: int = 3
    judge_usd: float = 0.11

    # One AI call
    ai_call_seconds: int = 80
    ai_tries: int = 3
    ai_waits_seconds: tuple[int, ...] = (2, 4)
    ai_waits_minutes: tuple[float, ...] = (1, 3, 10)  # still down after that? Then the case itself waits, with one try each time
    ai_calls_per_case: int = 15
    ai_longest_answer: int = 8000  # tokens, with its thinking. The longest in chat A had 6,409

    # The gate. A small AI sees one kind of line and nothing else. One takes it 1.9 seconds
    gate_at_once: int = 10
    gate_seconds: int = 20
    gate_longest_answer: int = 1000  # tokens

    # The crash-proof run. With an address, Temporal takes care of a case after a crash. Without one, a crashed case waits for "Try again", as online
    temporal_address: str | None = None
    temporal_queue: str = "cases"

    # Money, in dollars
    usd_per_case: float = 0.25
    usd_for_project: float | None = None  # None: no limit, only the one for each case. USD_FOR_PROJECT=30 sets one
    usd_already_spent: float = 4.12  # chat A, before there were any saved steps
    usd_spent_outside: float = 15.34  # real test runs since then that no database knows. Steps 4 and 5: five of INC-010. Step 6: two each of INC-003, 004 and 010. Step 7: INC-008 four times, INC-013 once, then all nine twice. Step 8: the simple rival on INC-001, and the exam twice. The breaks before V2: eight cases and 98 single lines. Step 9: all nine once, three alarms of the storm alone, INC-010 with two planted lies, and 48 single lines. Step 10: three failures of our own shop, one case each. Step 12: all nine once, five alarms of the storm alone, the planted lie twice, the 20 lines, one repair on a copy, and what was cut off because of a broken network and an AI that hung. Step 13: the four locked incidents once, and five cases of our own shop with and without a hint. Step 14: the 20 alarms of the storm one by one, as three cases, and the exam once with version 3
    usd_warn_at: float = 15  # only with a limit for the project
    # For a million tokens: new ones in, repeated ones in, and out
    usd_per_million_tokens: dict[str, tuple[float, float, float]] = Field({"gemini-4-hydrogen": (1.5, 0.075, 7.5), "gemini-3.5-flash-lite": (0.3, 0.3, 2.5)}, validate_default=True)

    @field_validator("usd_per_million_tokens")
    @classmethod
    def _a_price_for_each_model(cls, prices: dict[str, tuple[float, float, float]], others: ValidationInfo) -> dict[str, tuple[float, float, float]]:
        """Without one nobody can count what a case costs, so every case would stop."""
        used = [others.data.get("ai_model"), *(others.data.get("ai_models") or {}).values()]
        if missing := [one for one in dict.fromkeys(used) if one and one not in prices]:
            raise ValueError(f"there's no price for {' and '.join(missing)}")
        return prices

    # What an alarm may name: the six parts of the shop, the database, the load balancer and the machines
    known_services: frozenset[str] = frozenset({
        "catalog", "cart", "checkout", "payment", "notifications", "auth",
        "postgres", "edge", "web-1", "web-2", "web-3", "worker-1", "db-1", "db-2",
    })

    # One answer from a tool
    minutes_before: int = 30
    lines_per_answer: int = 30

    @property
    def server(self) -> str:
        """Whose cases these are. The live page and the Mac share one database."""
        return self.server_name or (ONLINE if self.k_service else ON_THE_MAC)

    @property
    def name_of_practice_shop(self) -> str | None:
        return self.practice_shop and f"our practice shop, {self.practice_shop.name}"


def load_settings(env_file: str | None = ".env") -> Settings:
    try:
        settings = Settings(_env_file=env_file)
        if settings.practice_shop is None and settings.k_service is None and (PRACTICE_SHOP / ".git").exists():
            settings = settings.model_copy(update={"practice_shop": PRACTICE_SHOP})
        return settings
    except ValidationError as error:
        # Only the names and the rule. The original error could show the values.
        problems = [f"{str(e['loc'][0]).upper()} ({e['msg']})" for e in error.errors(include_input=False)]
    raise SettingsProblem("The app can't start. Check these settings: " + ", ".join(problems))
