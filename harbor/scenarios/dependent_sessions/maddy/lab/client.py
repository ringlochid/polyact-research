#!/usr/bin/env python3
"""One SMTP connection to maddy, any number of messages on it; prints every step with the time and the reply.

    client.py [--port N] [--source ADDRESS] [--ehlo NAME] [--quiet] <step>...

A step is one of
    MSG <from> <rcpt>[,<rcpt>...] [subject]   a whole message: MAIL FROM, RCPT TO for each recipient, DATA, the text.
                                              If no recipient is accepted the transaction ends with RSET.
    ENV <from> <rcpt>[,<rcpt>...]             the envelope only (MAIL FROM and RCPT TO), then nothing
    SLEEP <seconds>
    anything else                             sent as an SMTP command

Times are seconds since the connection was made. With --quiet a MSG prints one line: the time it started, the time
it ended, and the reply that decided it (the reply to the end of DATA, or the first refusal).
"""

import socket
import sys
import time

args = sys.argv[1:]
port, source, ehlo, quiet = 2525, "127.0.0.1", "client.lab.test", False
while args and args[0].startswith("--"):
    flag = args.pop(0)
    if flag == "--quiet":
        quiet = True
    elif flag == "--port":
        port = int(args.pop(0))
    elif flag == "--source":
        source = args.pop(0)
    elif flag == "--ehlo":
        ehlo = args.pop(0)

sock = socket.create_connection(("127.0.0.1", port), timeout=60, source_address=(source, 0))
stream = sock.makefile("rb")
began = time.time()


def reply():
    while True:
        line = stream.readline().decode("utf-8", "replace").rstrip("\r\n")
        if not line:
            return "(connection closed)"
        if len(line) < 4 or line[3] != "-":
            return line


def say(command, show=True):
    sock.sendall(command.encode() + b"\r\n")
    answer = reply()
    if show and not quiet:
        print("%6.1fs  %s -> %s" % (time.time() - began, command.split("\r\n")[0], answer), flush=True)
    return answer


greeting = reply()
if not quiet:
    print("%6.1fs  connect -> %s" % (0.0, greeting), flush=True)
say("EHLO " + ehlo)
count = 0
for step in args:
    words = step.strip().split(" ", 3)
    if words[0] in ("MSG", "ENV"):
        count += 1
        started = time.time() - began
        sender, rcpts = words[1], words[2].split(",")
        subject = words[3] if len(words) > 3 else "message %d" % count
        decided = say("MAIL FROM:<%s>" % sender)
        accepted = 0
        if decided.startswith("2"):
            for rcpt in rcpts:
                answer = say("RCPT TO:<%s>" % rcpt)
                if answer.startswith("2"):
                    accepted += 1
                    if decided.startswith("2"):
                        decided = answer
                else:
                    decided = answer
        if words[0] == "MSG":
            if accepted:
                say("DATA")
                text = "From: <%s>\r\nTo: %s\r\nSubject: %s\r\nMessage-ID: <%d.%d@client.lab.test>\r\n\r\nbody of %s\r\n." % (
                    sender, ", ".join("<%s>" % r for r in rcpts), subject, int(time.time() * 1000), count, subject)
                sock.sendall(text.encode() + b"\r\n")
                decided = reply()
                if not quiet:
                    print("%6.1fs  (text of '%s') -> %s" % (time.time() - began, subject, decided), flush=True)
            else:
                say("RSET")
        if quiet:
            print("started %5.1fs  ended %5.1fs  %s: %s" % (started, time.time() - began, subject, decided), flush=True)
    elif words[0] == "SLEEP":
        time.sleep(float(words[1]))
    else:
        say(step)
