#!/usr/bin/env python3
"""A small IMAP client for the lab (plain text, no TLS).

    imapc.py [--port N] <user> <password> <command> [arguments]

    list                        every mailbox of the account with its number of messages
    msgs <mailbox>              one line per message: UID, flags, size, Delivered-To, To, Subject
    raw <mailbox> <uid>         the whole message as stored
    watch <mailbox> <seconds>   stay connected with the mailbox selected, send NOOP every second and print every
                                line the server sends with the time; at the end ask for the UIDs and flags of all
                                messages and for the text of the first one, and print what comes back
"""

import email
import imaplib
import socket
import sys
import time

args = sys.argv[1:]
port = 2546
if args and args[0] == "--port":
    port = int(args[1])
    args = args[2:]
user, password, command, rest = args[0], args[1], args[2], args[3:]


def stamp():
    return time.strftime("%H:%M:%S", time.gmtime())


if command == "watch":
    mailbox, seconds = rest[0], float(rest[1])
    sock = socket.create_connection(("127.0.0.1", port), timeout=5)
    stream = sock.makefile("rb")
    began = time.time()
    count = [0]

    def lines_until(tag):
        while True:
            try:
                line = stream.readline()
            except socket.timeout:
                print("%s   (no reply within 5 s)" % stamp(), flush=True)
                return
            if not line:
                print("%s   (the server closed the connection)" % stamp(), flush=True)
                sys.exit(0)
            text = line.decode("utf8", "replace").rstrip()
            if not (text.startswith(tag + " OK NOOP") or text.startswith(tag + " OK LOGIN")):
                print("%s   %s" % (stamp(), text[:200]), flush=True)
            if text.startswith(tag + " "):
                return

    def say(text, show=True):
        count[0] += 1
        tag = "c%d" % count[0]
        if show:
            print("%s > %s" % (stamp(), text if not text.startswith("LOGIN") else "LOGIN ..."), flush=True)
        sock.sendall(("%s %s\r\n" % (tag, text)).encode())
        lines_until(tag)

    stream.readline()
    say('LOGIN "%s" "%s"' % (user, password))
    say('SELECT "%s"' % mailbox)
    while time.time() - began < seconds:
        time.sleep(1)
        say("NOOP", show=False)
    say("FETCH 1:* (UID FLAGS)")
    say("FETCH 1 (BODY.PEEK[HEADER.FIELDS (SUBJECT)])")
    sys.exit(0)

box = imaplib.IMAP4("127.0.0.1", port)
box.login(user, password)
if command == "list":
    typ, names = box.list()
    for entry in names:
        name = entry.decode().rsplit(' "." ', 1)[-1] if b' "." ' in entry else entry.decode().split()[-1]
        name = name.strip('"')
        typ, data = box.status('"%s"' % name, "(MESSAGES UIDNEXT)")
        print(entry.decode(), "->", data[0].decode() if data and data[0] else typ)
elif command == "msgs":
    typ, data = box.select('"%s"' % rest[0], readonly=True)
    if typ != "OK":
        print("SELECT failed:", data)
        sys.exit(1)
    print("messages:", data[0].decode())
    typ, data = box.uid("SEARCH", "ALL")
    for uid in data[0].split():
        typ, got = box.uid("FETCH", uid, "(FLAGS RFC822.SIZE BODY.PEEK[HEADER.FIELDS (DELIVERED-TO TO SUBJECT)])")
        if typ != "OK" or not got or got[0] is None:
            print("uid", uid.decode(), "FETCH failed:", typ, got)
            continue
        meta = got[0][0].decode()
        header = email.message_from_bytes(got[0][1])
        flags = meta[meta.find("FLAGS"):].split(")")[0] + ")"
        size = meta.split("RFC822.SIZE ")[1].split()[0].rstrip(")") if "RFC822.SIZE" in meta else "?"
        print("uid %s  %s  size %s  Delivered-To: %s  To: %s  Subject: %s" % (
            uid.decode(), flags, size, header.get("Delivered-To"), header.get("To"), header.get("Subject")))
elif command == "raw":
    box.select('"%s"' % rest[0], readonly=True)
    typ, got = box.uid("FETCH", rest[1], "(BODY.PEEK[])")
    if typ != "OK" or not got or got[0] is None:
        print("FETCH failed:", typ, got)
    else:
        sys.stdout.write(got[0][1].decode("utf8", "replace"))
box.logout()
