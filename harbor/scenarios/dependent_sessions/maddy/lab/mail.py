#!/usr/bin/env python3
"""Sends one message to maddy and prints the reply to every step.

    mail.py <port> <ehlo name> <mail from> <rcpt> [source address]

Prints one line: the replies to connect, EHLO, MAIL, RCPT, DATA and the end of DATA, as far as the session got.
"""

import socket
import sys

port, ehlo, sender, rcpt = int(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4]
source = sys.argv[5] if len(sys.argv) > 5 else "127.0.0.1"
sock = socket.create_connection(("127.0.0.1", port), timeout=30, source_address=(source, 0))
stream = sock.makefile("rb")


def reply():
    lines = []
    while True:
        line = stream.readline().decode("utf-8", "replace").rstrip("\r\n")
        if not line:
            return "(connection closed)"
        lines.append(line)
        if len(line) < 4 or line[3] != "-":
            return lines[-1]


out = ["connect: " + reply()]
steps = [("EHLO", "EHLO %s" % ehlo), ("MAIL", "MAIL FROM:<%s>" % sender), ("RCPT", "RCPT TO:<%s>" % rcpt),
         ("DATA", "DATA"), ("end", "From: <%s>\r\nTo: <%s>\r\nSubject: probe\r\n\r\nbody\r\n." % (sender, rcpt))]
for name, command in steps:
    try:
        sock.sendall(command.encode() + b"\r\n")
    except OSError as error:
        out.append("%s: (send failed: %s)" % (name, error))
        break
    answer = reply()
    out.append("%s: %s" % (name, answer))
    if not answer.startswith(("2", "3")):
        break
print(" | ".join(out))
