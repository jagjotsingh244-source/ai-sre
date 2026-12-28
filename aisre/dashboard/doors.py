"""Two doors: everybody may read, but starting something needs the passcode.

Only the server knows the passcode. Whoever types it gets a pass: a cookie with an
end time and a seal. The seal is made with the passcode, so nobody else can make one.
"""

import hashlib
import hmac
import time

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import PlainTextResponse

from aisre.foundation.settings import Settings

COOKIE = "aisre_pass"
PASS_SECONDS = 12 * 60 * 60
LONGEST_PASSCODE = 1000  # bytes


async def read_up_to(request: Request, longest: int) -> bytes | None:
    """What was sent, or None if it's longer. It stops reading there, so nobody can fill the memory."""
    body = b""
    async for piece in request.stream():
        body += piece
        if len(body) > longest:
            return None
    return body


def _seal(settings: Settings, until: str) -> str:
    key = settings.passcode.get_secret_value().encode()
    return hmac.new(key, until.encode(), hashlib.sha256).hexdigest()


def make_pass(settings: Settings) -> str:
    until = str(int(time.time()) + PASS_SECONDS)
    return f"{until}.{_seal(settings, until)}"


def is_valid(settings: Settings, given: str) -> bool:
    until, _, seal = given.partition(".")
    if not hmac.compare_digest(seal.encode(), _seal(settings, until).encode()):
        return False
    return int(until) > time.time()


def needs_passcode(request: Request) -> None:
    """Put this on every address that starts something."""
    if not is_valid(request.app.state.settings, request.cookies.get(COOKIE, "")):
        raise HTTPException(401, "This needs the passcode")


router = APIRouter()


@router.get("/api/passcode")
def signed_in(request: Request) -> bool:
    return is_valid(request.app.state.settings, request.cookies.get(COOKIE, ""))


@router.post("/api/passcode")
async def enter(request: Request) -> Response:
    settings = request.app.state.settings
    given = await read_up_to(request, LONGEST_PASSCODE)
    if given is None or not hmac.compare_digest(given, settings.passcode.get_secret_value().encode()):
        return PlainTextResponse("Wrong passcode", 401)
    answer = Response(status_code=204)
    # On your own Mac there's no https, and Safari would drop a Secure cookie there.
    secure = request.url.hostname not in ("localhost", "127.0.0.1")
    answer.set_cookie(COOKIE, make_pass(settings), max_age=PASS_SECONDS, httponly=True, secure=secure, samesite="strict")
    return answer
