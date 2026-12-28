"""How to ask Gemini on Google Cloud. There's no key: the Mac uses its Google login, the live server its own identity."""

import json
import subprocess
import threading
import time
import urllib.error
import urllib.request
from functools import partial

from aisre.foundation.settings import Settings
from aisre.gateway.door import NoAnswer, Question, Reply, Send

ADDRESS = "https://aiplatform.googleapis.com/v1/projects/{}/locations/global/publishers/google/models/{}:generateContent"
IDENTITY = "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token"
WORTH_ANOTHER_TRY = {429, 500, 502, 503, 504}
PASS_SECONDS = 25 * 60  # Google's pass is good for longer

_lock = threading.Lock()
_pass: tuple[str, float] = ("", 0.0)


def _login(on_the_server: bool) -> str:
    global _pass
    with _lock:
        if time.monotonic() < _pass[1]:
            return _pass[0]
        try:
            if on_the_server:
                with urllib.request.urlopen(urllib.request.Request(IDENTITY, headers={"Metadata-Flavor": "Google"}), timeout=5) as answer:
                    given = json.load(answer)
                token, good_for = given["access_token"], min(PASS_SECONDS, given["expires_in"] - 60)
            else:
                token = subprocess.run(["gcloud", "auth", "print-access-token"], capture_output=True, text=True, check=True, timeout=20).stdout.strip()
                good_for = PASS_SECONDS
        except (OSError, subprocess.SubprocessError, ValueError, KeyError):
            raise NoAnswer("nobody is signed in to Google here", again=False) from None
        _pass = token, time.monotonic() + good_for
        return token


def body(question: Question) -> dict:
    return {
        "systemInstruction": {"parts": [{"text": question.instructions}]},
        "contents": [{"role": "user", "parts": [{"text": question.text}]}],
        "generationConfig": {
            "maxOutputTokens": question.most_tokens, "thinkingConfig": {"thinkingLevel": question.thinking.upper()},
            "responseMimeType": "application/json", "responseJsonSchema": question.form,
        },
    }


def read(answer: dict) -> Reply:
    used = answer.get("usageMetadata", {})
    first = (answer.get("candidates") or [{}])[0]
    text = "".join(part.get("text", "") for part in first.get("content", {}).get("parts", []) if not part.get("thought"))
    return Reply(text, {"STOP": "done", "MAX_TOKENS": "cut off"}.get(first.get("finishReason"), "refused"),
                 used.get("promptTokenCount", 0), used.get("cachedContentTokenCount", 0),
                 used.get("candidatesTokenCount", 0) + used.get("thoughtsTokenCount", 0))


def problem(code: int) -> NoAnswer:
    return NoAnswer(f"Google said {code}", again=code in WORTH_ANOTHER_TRY)


def _send(project: str, on_the_server: bool, question: Question, seconds: float) -> Reply:
    headers = {"Authorization": f"Bearer {_login(on_the_server)}", "Content-Type": "application/json"}
    request = urllib.request.Request(ADDRESS.format(project, question.model), json.dumps(body(question)).encode(), headers)
    try:
        with urllib.request.urlopen(request, timeout=seconds) as answer:
            return read(json.load(answer))
    except urllib.error.HTTPError as error:
        raise problem(error.code) from None
    except TimeoutError:
        raise NoAnswer("no answer in time", may_cost=True) from None
    except (OSError, ValueError):
        raise NoAnswer("the connection broke", may_cost=True) from None


def gemini(settings: Settings) -> Send:
    return partial(_send, settings.google_project, settings.k_service is not None)
