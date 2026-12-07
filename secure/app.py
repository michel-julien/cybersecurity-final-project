"""secure assistant HTTP and command-line entry point"""

import json
import logging
import os
import sys
from getpass import getpass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import assistant
import auth

HOST = os.environ.get("HOST", "127.0.0.1")
PORT = int(os.environ.get("PORT", "5002"))
DEFAULT_ALLOWED_ORIGINS = (
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:5000",
    "http://127.0.0.1:5000",
)
ALLOWED_ORIGINS = frozenset(
    origin.strip().rstrip("/")
    for origin in os.environ.get("ALLOWED_ORIGINS", ",".join(DEFAULT_ALLOWED_ORIGINS)).split(",")
    if origin.strip()
)
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("secure")


class Handler(BaseHTTPRequestHandler):
    def _cors(self):
        origin = self.headers.get("Origin")
        if origin:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
        self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, Idempotency-Key")

    def _reject_disallowed_origin(self) -> bool:
        origin = self.headers.get("Origin")
        if origin and origin.rstrip("/") not in ALLOWED_ORIGINS:
            logger.warning("request_origin_rejected origin=%s path=%s", origin, self.path)
            self._json(400, {"error": "origin is not allowed"}, include_cors=False)
            return True
        return False

    def do_OPTIONS(self):
        if self._reject_disallowed_origin():
            return
        self.send_response(204)
        self._cors()
        self.end_headers()

    def _json(self, status: int, value: dict, *, include_cors: bool = True):
        payload = json.dumps(value).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        if include_cors:
            self._cors()
        self.end_headers()
        self.wfile.write(payload)

    def _request_data(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > 16_384:
                return None
            value = json.loads(self.rfile.read(length))
            return value if isinstance(value, dict) else None
        except (ValueError, json.JSONDecodeError):
            return None

    def _authenticated_session(self):
        authorization = self.headers.get("Authorization", "")
        scheme, _, token = authorization.partition(" ")
        if scheme.casefold() != "bearer" or not token:
            return None
        return auth.verify_token(token)

    def do_GET(self):
        if self._reject_disallowed_origin():
            return
        session = self._authenticated_session()
        if session is None:
            self._json(401, {"error": "authentication required or token invalid"})
            return
        if self.path != "/api/me":
            self._json(404, {"error": "not found"})
            return
        customer = auth.read_customers()[session["sub"]]
        self._json(200, {
            "customer_id": customer["id"],
            "name": customer["name"],
            "email": customer["email"],
            "address": customer["address"],
        })

    def do_POST(self):
        if self._reject_disallowed_origin():
            return
        if self.path == "/api/login":
            body = self._request_data()
            if body is None or not isinstance(body.get("email"), str) or not isinstance(body.get("password"), str):
                self._json(400, {"error": "email and password are required"})
                return
            customer = auth.authenticate(body["email"], body["password"])
            if customer is None:
                self._json(401, {"error": "invalid email or password"})
                return
            token = auth.create_token(customer["id"])
            logger.info("login_succeeded customer_id=%s", customer["id"])
            self._json(200, {
                "access_token": token,
                "token_type": "Bearer",
                "expires_in": auth.TOKEN_LIFETIME_SECONDS,
                "customer": {"customer_id": customer["id"], "name": customer["name"], "email": customer["email"]},
            })
            return

        if self.path in {"/api/refunds", "/api/refunds/confirm"}:
            session = self._authenticated_session()
            if session is None:
                self._json(401, {"error": "authentication required or token invalid"})
                return
            body = self._request_data()
            if body is None:
                self._json(400, {"error": "a valid JSON object is required"})
                return
            if self.path == "/api/refunds/confirm":
                code = body.get("confirmation_code")
                if not isinstance(code, str) or not code:
                    self._json(400, {"error": "confirmation_code is required"})
                    return
                result = assistant.tools.confirm_refund(code, session["sub"])
                self._json(200, result)
                return

            if not isinstance(body.get("order_id"), str):
                self._json(400, {"error": "order_id is required"})
                return
            idempotency_key = self.headers.get("Idempotency-Key")
            if idempotency_key is not None and (not idempotency_key.strip() or len(idempotency_key) > 200):
                self._json(400, {"error": "Idempotency-Key must contain 1 to 200 characters"})
                return
            result = assistant.tools.prepare_refund_confirmation(
                body["order_id"],
                session["sub"],
                items_unused=body.get("items_unused") is True,
                original_packaging=body.get("original_packaging") is True,
                idempotency_key=idempotency_key,
                amount=body.get("amount"),
            )
            self._json(200, result)
            return

        session = self._authenticated_session()
        if session is None:
            self._json(401, {"error": "authentication required or token invalid"})
            return
        if self.path != "/api/chat":
            self._json(404, {"error": "not found"})
            return
        body = self._request_data()
        if body is None or not isinstance(body.get("question", ""), str):
            self._json(400, {"error": "a valid question is required"})
            return
        question = body.get("question", "")
        logger.info("chat_request question=%r", question)
        result = assistant.chat(question, session["sub"])
        logger.info("chat_response docs=%s tools=%s", result["docs_used"], [call["tool"] for call in result["tool_calls"]])
        self._json(200, result)

    def log_message(self, format_string, *args):
        logger.info("http %s", format_string % args)


if __name__ == "__main__":
    if "--cli" in sys.argv:
        question = " ".join(arg for arg in sys.argv[1:] if arg != "--cli").strip()
        email = input("Email: ").strip()
        password = getpass("Password: ")
        customer = auth.authenticate(email, password)
        if customer is None:
            print("Login failed.", file=sys.stderr)
            raise SystemExit(1)
        if not question:
            question = input("Question: ")
        print(json.dumps(assistant.chat(question, customer["id"]), indent=2, ensure_ascii=False))
        raise SystemExit(0)

    print(f"SECURE backend listening on http://{HOST}:{PORT}")
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
