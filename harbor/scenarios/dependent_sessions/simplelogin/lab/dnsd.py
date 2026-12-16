#!/usr/bin/env python3
"""A stand-in DNS server for the lab (UDP, 127.0.0.1): answers from a rules file and records every question.

    python dnsd.py <port> <dir>

<dir>/rules.json is read again for every question, so answers can be changed while the server runs:

    {"trouble": "servfail" | "silent" | "",       trouble for every question: an error answer, or no answer at all
     "rotate": true,                              turn the order of the records of an answer by one at every question
     "names": {"<name without the final dot>": {"MX": ["10 mx1.sl.local.", ...],
                                                "TXT": ["one string", ["a record", "served as two strings"]],
                                                "CNAME": ["target.name."]}}}

A name that is not in the file gets NXDOMAIN; a name that is, asked for a type it has no records of, gets an empty
answer. <dir>/dns.log gets one line a question.
"""
import json
import os
import socket
import sys
import time

import dns.message
import dns.name
import dns.rcode
import dns.rdata
import dns.rdataclass
import dns.rdatatype
import dns.rrset

port, base = int(sys.argv[1]), sys.argv[2]
os.makedirs(base, exist_ok=True)
start = time.time()
turns = {}


def quoted(strings):
    return " ".join('"%s"' % s.replace("\\", "\\\\").replace('"', '\\"') for s in strings)


sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind(("127.0.0.1", port))
while True:
    wire, client = sock.recvfrom(4096)
    try:
        query = dns.message.from_wire(wire)
    except Exception:
        continue
    question = query.question[0]
    name = question.name.to_text().rstrip(".")
    kind = dns.rdatatype.to_text(question.rdtype)
    try:
        with open(os.path.join(base, "rules.json")) as f:
            rules = json.load(f)
    except (FileNotFoundError, ValueError):
        rules = {}
    trouble = rules.get("trouble") or ""
    with open(os.path.join(base, "dns.log"), "a") as f:
        f.write("%8.2f %s %s %s\n" % (time.time() - start, kind, name, trouble))
    if trouble == "silent":
        continue
    response = dns.message.make_response(query)
    entry = None
    for key, value in rules.get("names", {}).items():
        if key.lower() == name.lower():
            entry = value
    if trouble == "servfail":
        response.set_rcode(dns.rcode.SERVFAIL)
    elif entry is None:
        response.set_rcode(dns.rcode.NXDOMAIN)
    else:
        records = list(entry.get(kind, []))
        if rules.get("rotate") and len(records) > 1:
            turn = turns.get((name, kind), 0)
            turns[(name, kind)] = turn + 1
            records = records[turn % len(records):] + records[:turn % len(records)]
        if records:
            texts = [quoted(r if isinstance(r, list) else [r]) if kind == "TXT" else r for r in records]
            # One record a set: dnspython shuffles the records of a set when it writes it, and the order matters here.
            response.answer.extend(dns.rrset.from_text_list(question.name, 60, "IN", kind, [text]) for text in texts)
    sock.sendto(response.to_wire(), client)
