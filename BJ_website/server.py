"""HTTP web server for the Blackjack free-coin web application (Solo & Multiplayer)."""

from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
from pathlib import Path
import socket
import traceback
from typing import Any, Dict, Optional, Tuple
from urllib.parse import parse_qs, urlparse

from blackjack_engine import BlackjackDatabase, BlackjackEngine, GameError
from multiplayer_table import MultiplayerManager

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
DEFAULT_DB_PATH = BASE_DIR / "data" / "blackjack.db"
SESSION_COOKIE_NAME = "bj_session"
SESSION_MAX_AGE_SECONDS = 60 * 60 * 24 * 30  # 30 days
MAX_REQUEST_BYTES = 16 * 1024


class BlackjackHTTPServer(ThreadingHTTPServer):
    """Threading HTTP server holding shared Solo and Multiplayer engines."""

    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        server_address: Tuple[str, int],
        engine: BlackjackEngine,
        mp_manager: MultiplayerManager,
        static_dir: Path = STATIC_DIR,
    ) -> None:
        self.engine = engine
        self.mp_manager = mp_manager
        self.static_dir = Path(static_dir).resolve()
        host, port = server_address
        if socket.has_ipv6 and host in ("", "0.0.0.0", "::"):
            self.address_family = socket.AF_INET6
            server_address = ("::", port)
        else:
            self.address_family = socket.AF_INET
        super().__init__(server_address, BlackjackRequestHandler)

    def server_bind(self) -> None:
        if self.address_family == socket.AF_INET6:
            self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        super().server_bind()


class BlackjackRequestHandler(BaseHTTPRequestHandler):
    """Serves static frontend assets and JSON API routes."""

    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:
        if os.environ.get("BLACKJACK_QUIET") == "1":
            return
        super().log_message(format, *args)

    def _extract_token(self) -> Optional[str]:
        cookie_header = self.headers.get("Cookie")
        if cookie_header:
            cookie = SimpleCookie()
            try:
                cookie.load(cookie_header)
                if SESSION_COOKIE_NAME in cookie:
                    val = cookie[SESSION_COOKIE_NAME].value.strip()
                    if val:
                        return val
            except Exception:
                pass
        return None

    def _extract_session_start(self) -> Optional[int]:
        raw = self.headers.get("X-Session-Start", "").strip()
        if not raw:
            return None
        try:
            val = int(raw)
            return val if val > 0 else None
        except ValueError:
            return None

    def _is_https_request(self) -> bool:
        proto = self.headers.get("X-Forwarded-Proto", "").lower()
        return proto == "https"

    def _validate_csrf(self) -> None:
        """Enforce JSON Content-Type and same-origin Origin header on state-mutating POSTs."""
        content_type = self.headers.get("Content-Type", "").lower()
        if not content_type.startswith("application/json"):
            raise GameError(
                "unsupported_media_type",
                "Content-Type must be application/json.",
                HTTPStatus.UNSUPPORTED_MEDIA_TYPE,
            )

        origin = self.headers.get("Origin", "").strip()
        if origin:
            host = self.headers.get("Host", "").strip()
            parsed_origin = urlparse(origin)
            if not host or parsed_origin.netloc != host:
                raise GameError(
                    "forbidden_origin",
                    "Cross-origin POST requests are forbidden.",
                    HTTPStatus.FORBIDDEN,
                )

    def _send_common_security_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "same-origin")

    def _send_json(
        self,
        status: int,
        payload: Dict[str, Any],
        session_token: Optional[str] = None,
    ) -> None:
        body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self._send_common_security_headers()
        if session_token:
            cookie_parts = [
                f"{SESSION_COOKIE_NAME}={session_token}",
                "Path=/",
                f"Max-Age={SESSION_MAX_AGE_SECONDS}",
                "HttpOnly",
                "SameSite=Lax",
            ]
            if self._is_https_request():
                cookie_parts.append("Secure")
            self.send_header("Set-Cookie", "; ".join(cookie_parts))
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> Dict[str, Any]:
        raw_len = self.headers.get("Content-Length", "0")
        try:
            length = int(raw_len)
        except ValueError as exc:
            raise GameError("bad_request", "Invalid Content-Length header.") from exc

        if length < 0 or length > MAX_REQUEST_BYTES:
            raise GameError("bad_request", "Request payload too large.", 413)
        if length == 0:
            return {}

        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except Exception as exc:
            raise GameError("bad_json", "Invalid JSON body.") from exc
        if not isinstance(data, dict):
            raise GameError("bad_json", "JSON body must be an object.")
        return data

    def _serve_static(self, path_str: str) -> None:
        rel_path = "index.html" if path_str in ("", "/") else path_str.lstrip("/")
        try:
            target = (self.server.static_dir / rel_path).resolve()  # type: ignore[attr-defined]
            target.relative_to(self.server.static_dir)  # type: ignore[attr-defined]
        except Exception:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "not_found", "message": "Not found."})
            return

        if not target.is_file():
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "not_found", "message": "Not found."})
            return

        content = target.read_bytes()
        mime, _ = mimetypes.guess_type(str(target))
        if target.suffix == ".js":
            mime = "application/javascript; charset=utf-8"
        elif target.suffix == ".css":
            mime = "text/css; charset=utf-8"
        elif target.suffix == ".html":
            mime = "text/html; charset=utf-8"
        elif not mime:
            mime = "application/octet-stream"

        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-cache")
        self._send_common_security_headers()
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        route = parsed.path
        qs = parse_qs(parsed.query)

        try:
            if route == "/api/health":
                self._send_json(HTTPStatus.OK, {"ok": True})
                return

            if route == "/api/state":
                token = self._extract_token()
                player, state = self.server.engine.get_state(token)  # type: ignore[attr-defined]
                self._send_json(
                    HTTPStatus.OK,
                    state,
                    session_token=player.token if player is not None else None,
                )
                return

            if route == "/api/table/state":
                token = self._extract_token()
                table_id = qs.get("table", [None])[0]
                player, state = self.server.mp_manager.get_table_state(  # type: ignore[attr-defined]
                    token, table_id=table_id
                )
                self._send_json(
                    HTTPStatus.OK,
                    state,
                    session_token=player.token if player is not None else None,
                )
                return

            if route == "/api/analytics":
                token = self._extract_token()
                session_start = self._extract_session_start()
                analytics_payload = self.server.engine.get_analytics(  # type: ignore[attr-defined]
                    token, session_start=session_start
                )
                self._send_json(HTTPStatus.OK, analytics_payload)
                return

            if route == "/api/leaderboard":
                board = self.server.engine.db.get_leaderboard()  # type: ignore[attr-defined]
                self._send_json(HTTPStatus.OK, {"leaderboard": board})
                return

            if route.startswith("/api/"):
                self._send_json(
                    HTTPStatus.NOT_FOUND,
                    {"error": "not_found", "message": "Unknown API endpoint."},
                )
                return

            self._serve_static(route)
        except GameError as exc:
            self._send_json(
                exc.status_code,
                {"error": exc.code, "message": exc.message},
            )
        except Exception:
            traceback.print_exc()
            self._send_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"error": "server_error", "message": "Unexpected server error."},
            )

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        route = parsed.path
        token = self._extract_token()
        engine: BlackjackEngine = self.server.engine  # type: ignore[attr-defined]
        mp: MultiplayerManager = self.server.mp_manager  # type: ignore[attr-defined]

        try:
            self._validate_csrf()
            body = self._read_json_body()
            session_token: Optional[str] = None

            # --- Solo Game Routes ---
            if route == "/api/game/deal":
                player, state = engine.deal(token, body.get("bet"))
                session_token = player.token
            elif route == "/api/game/insurance":
                player, state = engine.resolve_insurance(
                    token, bool(body.get("accept", False))
                )
                session_token = player.token
            elif route == "/api/game/hit":
                player, state = engine.hit(token)
                session_token = player.token
            elif route == "/api/game/stand":
                player, state = engine.stand(token)
                session_token = player.token
            elif route == "/api/game/double":
                double_face_down = bool(body.get("double_face_down", False))
                player, state = engine.double(
                    token, double_face_down=double_face_down
                )
                session_token = player.token
            elif route == "/api/game/split":
                player, state = engine.split(token)
                session_token = player.token

            # --- Multiplayer Table Routes ---
            elif route == "/api/table/join":
                player, state = mp.join_table(
                    token,
                    table_id=body.get("table_id"),
                    create_private=bool(body.get("create_private", False)),
                )
                session_token = player.token
            elif route == "/api/table/leave":
                state = mp.leave_table(token, table_id=body.get("table_id"))
            elif route == "/api/table/bet":
                player, state = mp.place_bet(
                    token,
                    table_id=body.get("table_id"),
                    bet=body.get("bet"),
                )
                session_token = player.token
            elif route == "/api/table/insurance":
                player, state = mp.submit_insurance(
                    token,
                    table_id=body.get("table_id"),
                    accept=bool(body.get("accept", False)),
                )
                session_token = player.token
            elif route == "/api/table/action":
                player, state = mp.submit_action(
                    token,
                    table_id=body.get("table_id"),
                    action=str(body.get("action", "")),
                    double_face_down=bool(body.get("double_face_down", False)),
                )
                session_token = player.token

            # --- Shared Wallet & Profile Routes ---
            elif route == "/api/coins/refill":
                kind = str(body.get("kind", "bonus"))
                player, state = engine.claim_free_coins(token, kind=kind)
                session_token = player.token
            elif route == "/api/player/profile":
                player, state = engine.update_profile(
                    token,
                    nickname=body.get("nickname"),
                )
                session_token = player.token
            else:
                self._send_json(
                    HTTPStatus.NOT_FOUND,
                    {"error": "not_found", "message": "Unknown API endpoint."},
                )
                return

            self._send_json(HTTPStatus.OK, state, session_token=session_token)
        except GameError as exc:
            self._send_json(
                exc.status_code,
                {"error": exc.code, "message": exc.message},
            )
        except Exception:
            traceback.print_exc()
            self._send_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"error": "server_error", "message": "Unexpected server error."},
            )


def create_server(
    host: str = "0.0.0.0",
    port: int = 8000,
    db_path: Optional[Path] = None,
) -> BlackjackHTTPServer:
    """Create a configured BlackjackHTTPServer instance."""
    resolved_db = Path(db_path) if db_path else Path(
        os.environ.get("BLACKJACK_DB_PATH", str(DEFAULT_DB_PATH))
    )
    db = BlackjackDatabase(resolved_db)
    engine = BlackjackEngine(db)
    mp_manager = MultiplayerManager(db)
    return BlackjackHTTPServer((host, port), engine, mp_manager)


def main() -> None:
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "8000"))
    server = create_server(host=host, port=port)
    print(f"Classic Black Jack server running on http://localhost:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server...")
    finally:
        server.engine.db.close()  # type: ignore[attr-defined]
        server.server_close()


if __name__ == "__main__":
    main()