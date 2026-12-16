#!/usr/bin/env python3
"""A small SMTP server for the lab: it answers each RCPT TO as its rules file says and records everything.

    downstream.py <port> <dir> [rules.json]

<dir>/log.jsonl gets one line per event (time, connection, what happened); every message the server accepts is
written to <dir>/msg-<n>.eml with the envelope in <dir>/msg-<n>.json. The rules file is read again for every
connection, so the behaviour can be changed while the server runs:

    {"rcpt": {"<address>": "<reply line>", ...},    reply to RCPT TO for that address (default: accept)
     "data_delay": <seconds>,                        wait before the reply to the end of DATA
     "data_reply": "<reply line>",                   reply to the end of DATA (default: accept)
     "greeting": "<reply line>",                     the first line sent to a client (default: 220)
     "greeting_delay": <seconds>,                    wait before the greeting
     "mail_reply": "<reply line>",                   reply to MAIL FROM (default: accept)
     "close_after_data": true}                       keep the message, then close without replying
"""

import json
import os
import socketserver
import sys
import threading
import time

PORT = int(sys.argv[1])
DIR = sys.argv[2]
RULES = sys.argv[3] if len(sys.argv) > 3 else None
os.makedirs(DIR, exist_ok=True)
lock = threading.Lock()
counters = {"conn": 0, "msg": 0}


def rules():
    if RULES and os.path.exists(RULES):
        with open(RULES) as f:
            return json.load(f)
    return {}


def record(conn, event, **fields):
    line = {"t": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()) + ".%03dZ" % (time.time() % 1 * 1000),
            "conn": conn, "event": event}
    line.update(fields)
    with lock:
        with open(os.path.join(DIR, "log.jsonl"), "a") as f:
            f.write(json.dumps(line) + "\n")


class Handler(socketserver.StreamRequestHandler):
    def reply(self, conn, text):
        record(conn, "reply", line=text)
        self.wfile.write(text.encode() + b"\r\n")
        self.wfile.flush()

    def handle(self):
        with lock:
            counters["conn"] += 1
            conn = counters["conn"]
        rule = rules()
        record(conn, "connect", peer="%s:%d" % self.client_address)
        if rule.get("greeting_delay"):
            time.sleep(rule["greeting_delay"])
        self.reply(conn, rule.get("greeting", "220 downstream.lab.test ESMTP lab"))
        if not rule.get("greeting", "2").startswith("2"):
            record(conn, "closed")
            return
        mail_from, rcpts = None, []
        while True:
            raw = self.rfile.readline()
            if not raw:
                record(conn, "closed")
                return
            line = raw.decode("utf-8", "replace").rstrip("\r\n")
            record(conn, "command", line=line)
            verb = line.split(" ")[0].upper()
            if verb in ("EHLO", "HELO"):
                self.wfile.write(b"250-downstream.lab.test\r\n250-ENHANCEDSTATUSCODES\r\n250 8BITMIME\r\n")
                self.wfile.flush()
            elif verb == "MAIL":
                mail_from, rcpts = line[line.find("<") + 1:line.find(">")], []
                self.reply(conn, rule.get("mail_reply", "250 2.1.0 Sender OK"))
            elif verb == "RCPT":
                address = line[line.find("<") + 1:line.find(">")]
                answer = rule.get("rcpt", {}).get(address, "250 2.1.5 Recipient OK")
                if answer.startswith("2"):
                    rcpts.append(address)
                self.reply(conn, answer)
            elif verb == "DATA":
                if not rcpts:
                    self.reply(conn, "503 5.5.1 No valid recipients")
                    continue
                self.reply(conn, "354 Go ahead")
                body = []
                while True:
                    data = self.rfile.readline()
                    if not data or data in (b".\r\n", b".\n"):
                        break
                    body.append(data[1:] if data.startswith(b"..") else data)
                record(conn, "data_end", bytes=sum(len(b) for b in body))
                answer = rule.get("data_reply", "250 2.0.0 Message accepted")
                # The message is kept as soon as it has arrived; a held reply comes after that.
                if answer.startswith("2"):
                    with lock:
                        counters["msg"] += 1
                        number = counters["msg"]
                    with open(os.path.join(DIR, "msg-%d.eml" % number), "wb") as f:
                        f.write(b"".join(body))
                    with open(os.path.join(DIR, "msg-%d.json" % number), "w") as f:
                        json.dump({"conn": conn, "from": mail_from, "rcpts": rcpts}, f)
                    record(conn, "stored", number=number, mail_from=mail_from, rcpts=rcpts)
                if rule.get("close_after_data"):
                    record(conn, "closed_without_reply")
                    return
                if rule.get("data_delay"):
                    time.sleep(rule["data_delay"])
                try:
                    self.reply(conn, answer)
                except OSError as error:
                    record(conn, "reply_failed", error=str(error))
                    return
                mail_from, rcpts = None, []
            elif verb == "RSET":
                mail_from, rcpts = None, []
                self.reply(conn, "250 2.0.0 Reset")
            elif verb == "NOOP":
                self.reply(conn, "250 2.0.0 OK")
            elif verb == "QUIT":
                self.reply(conn, "221 2.0.0 Bye")
                return
            else:
                self.reply(conn, "502 5.5.1 Command not implemented")


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


if __name__ == "__main__":
    Server(("127.0.0.1", PORT), Handler).serve_forever()
