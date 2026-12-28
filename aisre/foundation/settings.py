"""One place for settings: every limit, model and key is read here and nowhere else."""

from pathlib import Path

from pydantic import Field, SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict


ENVIRONMENT = Path(__file__).parents[2] / "environment"
LIVE_LINK = "https://ai-sre-736055374166.asia-south1.run.app"


class SettingsProblem(SystemExit):
    """Stops the app at the start, and says which setting is the problem."""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(frozen=True, extra="ignore")

    # Keys. They come from .env or the server's settings, and never leave the server.
    # The passcode is long because the door is public and anybody may guess.
    passcode: SecretStr = Field(min_length=12, max_length=200)
    database_url: SecretStr = Field(min_length=1)

    # Langfuse gets a copy of every step's time and cost. Without the first two, nothing is sent
    langfuse_secret_key: SecretStr | None = None
    langfuse_project_id: str | None = None
    langfuse_host: str = "https://cloud.langfuse.com"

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

    # The AI
    google_project: str = "pinecart-ai-sre"
    ai_model: str = "gemini-4-hydrogen"
    ai_thinking: str = "medium"
    ai_less_thinking: str = "low"  # for the judge of a storm, and after an answer that was cut off. On INC-008 medium used up all 8,000 tokens and wrote nothing
    ai_models: dict[str, str] = {}  # another model for one job, such as {"judge": "..."}. It needs a price below
    k_service: str | None = None  # Cloud Run sets this. So it's there on the live server, and nowhere else

    # One case
    case_seconds: int = 180
    investigate_seconds: int = 120
    cases_at_once: int = 1
    picked_tests_per_case: int = 10
    # Kept back from the investigation, so there's always a judge: two full answers, and one more call if one is broken. On INC-003 two cost $0.101
    judge_calls: int = 3
    judge_usd: float = 0.11

    # One AI call
    ai_call_seconds: int = 80
    ai_tries: int = 3
    ai_waits_seconds: tuple[int, ...] = (2, 4)
    ai_calls_per_case: int = 15
    ai_longest_answer: int = 8000  # tokens, with its thinking. The longest in chat A had 6,409

    # Money, in dollars
    usd_per_case: float = 0.25
    usd_for_project: float = 20
    usd_already_spent: float = 4.12  # chat A, before there were any saved steps
    usd_spent_outside: float = 4.21  # real test runs since then that no database knows. Steps 4 and 5: five of INC-010. Step 6: two each of INC-003, 004 and 010. Step 7: INC-008 four times, INC-013 once, then all nine twice. Step 8: the simple rival on INC-001
    usd_warn_at: float = 15
    # For a million tokens: new ones in, repeated ones in, and out
    usd_per_million_tokens: dict[str, tuple[float, float, float]] = {"gemini-4-hydrogen": (1.5, 0.075, 7.5)}

    # What an alarm may name: the six parts of the shop, the database, the load balancer and the machines
    known_services: frozenset[str] = frozenset({
        "catalog", "cart", "checkout", "payment", "notifications", "auth",
        "postgres", "edge", "web-1", "web-2", "web-3", "worker-1", "db-1", "db-2",
    })

    # One answer from a tool
    minutes_before: int = 30
    lines_per_answer: int = 30


def load_settings(env_file: str | None = ".env") -> Settings:
    try:
        return Settings(_env_file=env_file)
    except ValidationError as error:
        # Only the names and the rule. The original error could show the values.
        problems = [f"{str(e['loc'][0]).upper()} ({e['msg']})" for e in error.errors(include_input=False)]
    raise SettingsProblem("The app can't start. Check these settings: " + ", ".join(problems))
