#!/usr/bin/env python3
"""A stand-in for the next mail server (Postfix): a small SMTP server whose behaviour is read from a file.

    python sink.py <port> <dir>

<dir>/mode holds the behaviour, read again at every connection; one line, optionally ending in "for <address>" to
apply it to one recipient only (everyone else is served normally):

    ok                 take the message
    silent             accept the connection and say nothing
    greet421           greet with 421 and close
    rcpt451 / rcpt550  refuse the recipient with that reply
    slow <seconds>     take the message, and answer the end of DATA only after that many seconds
    drop               take the message, then close the connection without answering the end of DATA

Every message taken is written to <dir>/mail/<n>.eml (envelope in the first two lines); <dir>/sink.log has one line
an event with the time since the sink started.
"""
import os
import socket
import sys
import threading
import time

port, base = int(sys.argv[1]), sys.argv[2]
os.makedirs(os.path.join(base, "mail"), exist_ok=True)
start = time.time()
lock = threading.Lock()
count = [len(os.listdir(os.path.join(base, "mail")))]


def log(text):
    with lock:
        with open(os.path.join(base, "sink.log"), "a") as f:
            f.write("%8.2f %s\n" % (time.time() - start, text))


def mode():
    try:
        with open(os.path.join(base, "mode")) as f:
            words = f.read().split()
    except FileNotFoundError:
        words = []
    if not words:
        return "ok", None, None
    only = words[words.index("for") + 1].lower() if "for" in words else None
    arg = words[1] if len(words) > 1 and words[1] != "for" else None
    return words[0], arg, only


def serve(conn, number):
    kind, arg, only = mode()
    log("c%d connect mode=%s%s" % (number, kind, " for " + only if only else ""))
    f = conn.makefile("rwb", buffering=0)

    def say(line):
        f.write(line.encode() + b"\r\n")

    try:
        if kind == "silent" and not only:
            while conn.recv(4096):
                pass
            log("c%d closed by the client" % number)
            return
        if kind == "greet421" and not only:
            say("421 mail-out.internal service not available")
            return
        say("220 mail-out.internal ESMTP")
        mail_from, rcpts, applies = "", [], not only
        while True:
            line = f.readline()
            if not line:
                log("c%d closed by the client" % number)
                return
            text = line.decode("utf8", "replace").strip()
            verb = text.upper()
            if verb.startswith(("EHLO", "HELO")):
                f.write(b"250-mail-out.internal\r\n250-8BITMIME\r\n250 SMTPUTF8\r\n")
            elif verb.startswith("MAIL FROM"):
                mail_from, rcpts = text[10:], []
                say("250 ok")
            elif verb.startswith("RCPT TO"):
                address = text[8:].strip().strip("<>").lower()
                if only:
                    applies = address == only
                if kind in ("rcpt451", "rcpt550") and applies:
                    say("451 4.3.0 temporary failure" if kind == "rcpt451" else "550 5.1.1 no such user")
                    log("c%d refused %s with %s" % (number, address, kind[4:]))
                else:
                    rcpts.append(address)
                    say("250 ok")
            elif verb == "DATA":
                say("354 go ahead")
                data = b""
                while not data.endswith(b"\r\n.\r\n"):
                    chunk = conn.recv(65536)
                    if not chunk:
                        return
                    data += chunk
                with lock:
                    count[0] += 1
                    n = count[0]
                with open(os.path.join(base, "mail", "%03d.eml" % n), "wb") as out:
                    out.write(("X-Sink-Mail-From: %s\r\nX-Sink-Rcpt-To: %s\r\n" % (mail_from, ",".join(rcpts))).encode())
                    out.write(data[:-5].replace(b"\r\n..", b"\r\n."))
                log("c%d took message %03d for %s" % (number, n, ",".join(rcpts)))
                if kind == "drop" and applies:
                    log("c%d closing without a reply" % number)
                    return
                if kind == "slow" and applies:
                    time.sleep(float(arg))
                    log("c%d answering after %s s" % (number, arg))
                try:
                    say("250 queued as %03d" % n)
                except OSError:
                    log("c%d the client had gone before the reply" % number)
                    return
            elif verb == "QUIT":
                say("221 bye")
                return
            else:
                say("250 ok")
    except OSError as e:
        log("c%d error %s" % (number, e))
    finally:
        try:
            conn.close()
        except OSError:
            pass


server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
server.bind(("127.0.0.1", port))
server.listen(50)
log("listening on %d" % port)
number = 0
while True:
    connection, _ = server.accept()
    number += 1
    threading.Thread(target=serve, args=(connection, number), daemon=True).start()
