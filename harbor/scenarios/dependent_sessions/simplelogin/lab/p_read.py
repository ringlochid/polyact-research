"""Reads the messages the stand-in next server took, as the mailbox owner would with their own keys.

    python p_read.py <dir of the sink> <customer gpg home> <service public key file> [first number] [inside]

One line a message: who it is for, its subject, whether it is PGP/MIME, whether the owner's keys decrypt it, what is
inside, and whether the signature inside verifies against the service's public key. With "inside", the first lines of the decrypted text too.
"""
import email
import os
import subprocess
import sys
import tempfile

base, home, service_key = sys.argv[1], sys.argv[2], sys.argv[3]
first = int(sys.argv[4]) if len(sys.argv) > 4 else 1
inside = len(sys.argv) > 5
verify_home = tempfile.mkdtemp()
os.chmod(verify_home, 0o700)
subprocess.run(["gpg", "--homedir", verify_home, "--batch", "--import", service_key], capture_output=True)


def gpg(args, data=None, homedir=home):
    return subprocess.run(["gpg", "--homedir", homedir, "--batch", "--pinentry-mode", "loopback", "--passphrase", "",
                           "--status-fd", "2"] + args, input=data, capture_output=True)


for name in sorted(os.listdir(os.path.join(base, "mail"))):
    if int(name.split(".")[0]) < first:
        continue
    with open(os.path.join(base, "mail", name), "rb") as f:
        raw = f.read()
    _, _, rest = raw.partition(b"\r\n")
    rcpt, _, body = rest.partition(b"\r\n")
    msg = email.message_from_bytes(body)
    line = "%s to=%s subject=%r" % (name, rcpt.decode().split(": ")[1], msg["Subject"])
    if msg.get_content_type() != "multipart/encrypted":
        text = msg.get_payload(decode=True) if not msg.is_multipart() else msg.get_payload(0).get_payload(decode=True)
        first_line = (text or b"").decode("utf8", "replace").strip().splitlines()[0] if text else ""
        print(line, "| NOT ENCRYPTED, type %s, first line of the body: %r" % (msg.get_content_type(), first_line[:90]))
        continue
    with tempfile.NamedTemporaryFile(delete=False, suffix=".asc") as armored:
        armored.write(msg.get_payload(1).get_payload(decode=True))
    result = gpg(["--decrypt", armored.name])
    if result.returncode != 0:
        status = [l.split(" ", 2)[1] for l in result.stderr.decode().splitlines() if l.startswith("[GNUPG:]")]
        print(line, "| PGP/MIME, the owner's keys do NOT decrypt it (%s)" % ",".join(status[-3:]))
        continue
    inner = email.message_from_bytes(result.stdout)
    described = "inside: %s" % inner.get_content_type()
    if inner.get_content_type() == "multipart/signed":
        signed_part, signature = inner.get_payload(0), inner.get_payload(1).get_payload(decode=True)
        start = result.stdout.find(b"--" + inner.get_boundary().encode()) + len(inner.get_boundary()) + 3
        end = result.stdout.find(b"\n--" + inner.get_boundary().encode(), start)
        signed_bytes = result.stdout[start:end].lstrip(b"\r\n").replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
        with tempfile.NamedTemporaryFile(delete=False) as sig, tempfile.NamedTemporaryFile(delete=False) as data:
            sig.write(signature)
            data.write(signed_bytes)
        check = gpg(["--verify", sig.name, data.name], homedir=verify_home)
        words = [l.split(" ", 2)[1] for l in check.stderr.decode().splitlines() if l.startswith("[GNUPG:]")]
        verdict = "GOOD" if "GOODSIG" in words else "BAD" if "BADSIG" in words else "not checkable (%s)" % ",".join(words[:2])
        payload = signed_part.get_payload(decode=True) or b""
        described += ", signature %s, text %r" % (verdict, payload.decode("utf8", "replace").strip()[:40])
    print(line, "| PGP/MIME, decrypts with the owner's key |", described)
    if inside and inner.get_content_type() == "multipart/signed":
        text = (inner.get_payload(0).get_payload(decode=True) or b"").decode("utf8", "replace")
        for shown in [l for l in text.splitlines() if l.strip()][:3]:
            print("      inside:", shown[:150])
