"""The practice shop's own door, only for this Mac. Everybody here may look. Breaking it and putting it back needs one key, a fix needs the Dispatcher's."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import TYPE_CHECKING, Any

from aisre.foundation.refused import Refused

if TYPE_CHECKING:
    from aisre.shop.keeper import Keeper

LONGEST = 1000  # bytes


def open_door(keeper: "Keeper", port: int) -> ThreadingHTTPServer:
    class Door(BaseHTTPRequestHandler):
        def _answer(self, status: int, body: Any) -> None:
            data = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:
            self._answer(200, keeper.state()) if self.path == "/state" else self._answer(404, {"detail": "There's nothing here"})

        def do_POST(self) -> None:
            if not keeper.allowed(self.headers.get("X-Shop-Key", ""), a_fix=self.path == "/fix"):
                return self._answer(401, {"detail": "This needs the practice shop's key"})
            try:
                length = int(self.headers.get("Content-Length") or 0)
                sent = json.loads(self.rfile.read(min(length, LONGEST)) or b"{}")
                if self.path == "/break":
                    keeper.break_it(str(sent.get("failure")))
                elif self.path == "/back":
                    keeper.put_back()
                elif self.path == "/fix":
                    return self._answer(200, keeper.fix(sent))
                else:
                    return self._answer(404, {"detail": "There's nothing here"})
            except Refused as no:
                return self._answer(409, {"detail": str(no)})
            except (ValueError, AttributeError):
                return self._answer(400, {"detail": "This can't be read"})
            self._answer(202, {})

        def log_message(self, *_: Any) -> None:
            pass

    try:
        door = ThreadingHTTPServer(("127.0.0.1", port), Door)
    except OSError:
        raise Refused(f"Port {port} is taken. Does the practice shop run already?") from None
    threading.Thread(target=door.serve_forever, daemon=True, name="door").start()
    return door
