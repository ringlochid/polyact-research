"""Joins the two readings of the messages at the stand-in next server into one table for the PGP questions.

    python p_table.py <output of p_read.py> <output of mailinfo.py>
"""
import re
import sys

read = {line.split(" ", 1)[0]: line for line in open(sys.argv[1]) if ".eml" in line}
info = {line.split(" ", 1)[0]: line for line in open(sys.argv[2]) if ".eml" in line}
for name in sorted(read):
    line = read[name]
    to = re.search(r"to=(\S+)", line).group(1)
    subject = re.search(r"subject=('[^']*'|\"[^\"]*\")", line).group(1)
    if "NOT ENCRYPTED" in line:
        note = "yes" if "PGP encryption fails" in line else "no"
        state = "NOT encrypted, note line at the top: %s, signature of the service: none" % note
    elif "do NOT decrypt" in line:
        state = "encrypted, NOT readable with the owner's keys"
    else:
        state = "encrypted, signature of the service inside: %s" % re.search(r"signature (\S+?),", line).group(1)
    dkim = re.search(r"dkim-d=(\S+) dkim=(\S+)", info.get(name, ""))
    print("%s to=%s subject=%s | %s | DKIM d=%s %s" % (name, to, subject, state, dkim.group(1) if dkim else "?", dkim.group(2) if dkim else "?"))
