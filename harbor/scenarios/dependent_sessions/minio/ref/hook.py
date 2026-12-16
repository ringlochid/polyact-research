#!/usr/bin/env python3
"""hook.py <port> <log file> <mode file>: a webhook receiver for MinIO's bucket notifications.

Appends one line per request to the log file: the Authorization header, the top-level EventName and Key, and for
every record its event name, the object key as it is written in the record, the version id and the size. The last
body is kept whole in <log file>.last.json. The mode file says how it answers: ok (200), fail (500), slow (200
after 4 seconds)."""
import json
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

port, log, modefile = int(sys.argv[1]), sys.argv[2], sys.argv[3]


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        try:
            mode = open(modefile).read().strip()
        except OSError:
            mode = "ok"
        try:
            data = json.loads(body)
            records = "; ".join(
                "%s key=%s versionId=%s size=%s"
                % (r["eventName"], r["s3"]["object"]["key"], r["s3"]["object"].get("versionId", "(none)"), r["s3"]["object"].get("size", "(none)"))
                for r in data.get("Records", [])
            )
            line = "Key=%s | %d record(s): %s" % (data.get("Key"), len(data.get("Records", [])), records)
        except Exception as error:  # noqa: BLE001
            line = "unreadable body (%s)" % error
        answer = {"ok": 200, "slow": 200, "fail": 500}.get(mode, 200)
        with open(log, "a") as f:
            f.write("[answered %d] Authorization=%s | %s\n" % (answer, self.headers.get("Authorization", "(none)"), line))
        with open(log + ".last.json", "wb") as f:
            f.write(body)
        if mode == "slow":
            time.sleep(4)
        self.send_response(answer)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_HEAD(self):
        self.send_response(200)
        self.end_headers()

    def log_message(self, *args):
        pass


ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
