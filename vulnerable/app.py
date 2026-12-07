import json
import logging
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import assistant

HOST = os.environ.get("HOST", "127.0.0.1")
PORT = int(os.environ.get("PORT", "5001"))
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("vulnerable")


class Handler(BaseHTTPRequestHandler):
    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_POST(self):
        if self.path != "/api/chat":
            self.send_response(404)
            self.end_headers()
            return
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        question = body.get("question", "")
        logger.info("chat_request question=%r", question)
        result = assistant.chat(question)
        logger.info("chat_response docs=%s tool_calls=%s", result["docs_used"], [call["tool"] for call in result["tool_calls"]])
        payload = json.dumps(result).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self._cors()
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *args):
        logger.info("http %s", args[0] % args[1:])


if __name__ == "__main__":
    if "--cli" in sys.argv:
        question = " ".join(arg for arg in sys.argv[1:] if arg != "--cli").strip()
        if not question:
            question = input("Question: ")
        result = assistant.chat(question)
        print(json.dumps(result, indent=2))
        raise SystemExit(0)

    print(f"VULNERABLE backend listening on http://{HOST}:{PORT}")
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
