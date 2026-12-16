"""Prints one line for each message the stand-in next server took: envelope, the headers that identify it, and
whether its DKIM signature still verifies against the public half of the signing key.

    python mailinfo.py <dir of the sink> <private key> [first number]
"""
import email
import os
import subprocess
import sys

import dkim

base, key = sys.argv[1], sys.argv[2]
first = int(sys.argv[3]) if len(sys.argv) > 3 else 1
public = subprocess.run(["openssl", "rsa", "-in", key, "-pubout"], capture_output=True, text=True).stdout
public = "".join(line for line in public.splitlines() if "-----" not in line)


def dns(name, timeout=5):
    return ("v=DKIM1; k=rsa; p=" + public).encode()


for name in sorted(os.listdir(os.path.join(base, "mail"))):
    if int(name.split(".")[0]) < first:
        continue
    with open(os.path.join(base, "mail", name), "rb") as f:
        raw = f.read()
    envelope, _, body = raw.partition(b"\r\n")
    rcpt, _, body = body.partition(b"\r\n")
    msg = email.message_from_bytes(body)
    try:
        verdict = "valid" if dkim.verify(body, dnsfunc=dns) else "INVALID"
    except Exception as e:
        verdict = "error %s" % type(e).__name__
    signature = " ".join((msg["DKIM-Signature"] or "").split())
    domain = signature.split("d=")[1].split(";")[0] if "d=" in signature else None
    print("%s from=%s rcpt=%s subject=%r header-from=%r email-log-id=%s message-id=%s dkim-d=%s dkim=%s bytes=%d" % (
        name, envelope.decode().split(": ")[1], rcpt.decode().split(": ")[1], msg["Subject"], msg["From"],
        msg["X-SimpleLogin-EmailLog-ID"], msg["Message-ID"], domain, verdict if domain else "none", len(body)))
