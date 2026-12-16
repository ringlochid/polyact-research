#!/usr/bin/env python3
"""A small DNS server for the lab: answers A and TXT questions from a rules file and records every question.

    dns.py <port> <dir> <rules.json>

The rules file is read again for every question, so answers can be changed while the server runs:

    {"names": {"<name without the final dot>": {"A": ["127.0.0.2"], "TXT": ["why"],
                                                "delay": <seconds before the answer>,
                                                "rcode": <DNS response code instead of an answer, 2 = SERVFAIL>,
                                                "drop": true to send no answer at all}}}

A name that is not in the file gets NXDOMAIN; a name that is, asked for another type, gets an empty answer.
<dir>/log.jsonl gets one line per question (time, name, type).
"""

import json
import os
import socketserver
import struct
import sys
import threading
import time

PORT, DIR, RULES = int(sys.argv[1]), sys.argv[2], sys.argv[3]
os.makedirs(DIR, exist_ok=True)
lock = threading.Lock()
TYPES = {1: "A", 16: "TXT", 28: "AAAA"}


def question(packet):
    labels, at = [], 12
    while packet[at]:
        labels.append(packet[at + 1:at + 1 + packet[at]].decode("ascii", "replace"))
        at += 1 + packet[at]
    qtype, _ = struct.unpack("!HH", packet[at + 1:at + 5])
    return ".".join(labels).lower(), qtype, packet[12:at + 5]


def answer(packet):
    name, qtype, raw_question = question(packet)
    with lock:
        with open(os.path.join(DIR, "log.jsonl"), "a") as f:
            f.write(json.dumps({"t": time.strftime("%H:%M:%S", time.gmtime()) + ".%03d" % (time.time() % 1 * 1000),
                                "name": name, "type": TYPES.get(qtype, qtype)}) + "\n")
    with open(RULES) as f:
        rule = json.load(f).get("names", {}).get(name)
    if rule and rule.get("delay"):
        time.sleep(rule["delay"])
    if rule and rule.get("drop"):
        return None
    rcode = 3 if rule is None else rule.get("rcode", 0)
    records = []
    if rule and rcode == 0:
        if qtype == 1:
            records = [bytes(int(part) for part in address.split(".")) for address in rule.get("A", [])]
        elif qtype == 16:
            records = [bytes([len(text)]) + text.encode() for text in rule.get("TXT", [])]
    header = packet[:2] + struct.pack("!HHHHH", 0x8180 | rcode, 1, len(records), 0, 0)
    body = b"".join(b"\xc0\x0c" + struct.pack("!HHIH", qtype, 1, 0, len(data)) + data for data in records)
    return header + raw_question + body


class Handler(socketserver.BaseRequestHandler):
    def handle(self):
        packet, sock = self.request
        try:
            reply = answer(packet)
        except Exception as error:  # a question this server cannot read gets no answer
            sys.stderr.write("unreadable question: %s\n" % error)
            return
        if reply is not None:
            sock.sendto(reply, self.client_address)


class Server(socketserver.ThreadingUDPServer):
    allow_reuse_address = True
    daemon_threads = True


if __name__ == "__main__":
    Server(("127.0.0.1", PORT), Handler).serve_forever()
