"""Prints what a message looks like on the wire to someone without any key: the headers a reader sees and the parts.

    python p_wire.py <message file of the sink>
"""
import email
import sys

with open(sys.argv[1], "rb") as f:
    raw = f.read()
body = raw.split(b"\r\n", 2)[2]
msg = email.message_from_bytes(body)
for name in ("Subject", "From", "To"):
    value = " ".join(str(msg[name]).split())
    print("   %s: %s" % (name, value.replace(value.split("<")[-1].split("@")[0], "<reverse alias>") if name == "From" and "<" in value else value))
print("   Content-Type: %s; protocol=%s" % (msg.get_content_type(), msg.get_param("protocol")))
for part in msg.get_payload() if msg.is_multipart() else []:
    text = part.get_payload(decode=True) or b""
    print("   part %s: %r" % (part.get_content_type(), text.decode("utf8", "replace").strip().splitlines()[0][:40]))
print("   the words of the body ('Body of') appear in the clear: %s" % ("yes" if b"Body of" in body else "no"))
