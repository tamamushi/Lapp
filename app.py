import argparse
import base64
import hashlib
import hmac
import json
import os
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
parser.add_argument("--demo", action="store_true")
args = parser.parse_args()
secret = b"local-demo" if args.demo else os.getenv("LINE_CHANNEL_SECRET", "").encode()
password = "" if args.demo else os.environ["ADMIN_PASSWORD"]
if not args.demo and not password:
    parser.error("Set ADMIN_PASSWORD")
db = ROOT / ("demo.sqlite" if args.demo else "messages.sqlite")


pg = None if args.demo else os.getenv("DATABASE_URL")

def connect():
    if pg:
        import psycopg
        return psycopg.connect(pg)
    return sqlite3.connect(db)

def store(events):
    with connect() as con:
        con.execute("CREATE TABLE IF NOT EXISTS inbox(id TEXT PRIMARY KEY, sender TEXT, time BIGINT, body TEXT)")
        for event in events:
            if event["type"] != "message" or event["source"]["type"] != "user":
                continue
            msg = event["message"]
            body = msg["text"] if msg["type"] == "text" else "［" + msg["type"] + "］"
            slots = "%s,%s,%s,%s" if pg else "?,?,?,?"
            con.execute(f"INSERT INTO inbox VALUES ({slots}) ON CONFLICT(id) DO NOTHING",
                        (msg["id"], event["source"]["userId"], event["timestamp"], body))


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, body=b"", kind="text/plain", headers=()):
        self.send_response(status)
        for key, value in headers:
            self.send_header(key, value)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/healthz":
            return self.reply(200, b"ok")
        auth = "Basic " + base64.b64encode(("admin:" + password).encode()).decode()
        if not args.demo and not hmac.compare_digest(auth.encode(), self.headers.get("Authorization", "").encode()):
            return self.reply(401, headers=[("WWW-Authenticate", 'Basic realm="LINE Inbox"')])
        if self.path == "/":
            return self.reply(200, (ROOT / "index.html").read_bytes(), "text/html; charset=utf-8")
        if self.path == "/messages":
            with connect() as con:
                rows = con.execute("SELECT sender,time,body FROM inbox ORDER BY time DESC,id DESC LIMIT 500").fetchall()
            return self.reply(200, json.dumps(rows).encode(), "application/json")
        self.reply(404)

    def do_POST(self):
        if self.path != "/webhook":
            return self.reply(404)
        if not secret:
            return self.reply(503, b"Channel not configured")
        try:
            size = int(self.headers.get("Content-Length", "-1"))
            if not 0 <= size <= 2_000_000:
                return self.reply(413)
            raw = self.rfile.read(size)
            signature = base64.b64encode(hmac.digest(secret, raw, hashlib.sha256))
            if not hmac.compare_digest(signature, self.headers.get("X-Line-Signature", "").encode()):
                return self.reply(403)
            store(json.loads(raw)["events"])
        except (ValueError, KeyError, TypeError):
            return self.reply(400)
        self.reply(200)


store([])
ThreadingHTTPServer(("127.0.0.1" if args.demo else os.getenv("HOST", "127.0.0.1"),
                     int(os.getenv("PORT", "8000"))), Handler).serve_forever()
