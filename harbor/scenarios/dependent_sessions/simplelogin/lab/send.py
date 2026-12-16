#!/usr/bin/env python3
"""Sends one message to the mail handler the way a sending server would, and prints what it is told and when.

    python send.py <port> <mail from> <rcpt to>[,<rcpt to>...] [subject]
"""
import smtplib
import sys
import time
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

port, mail_from, rcpts = int(sys.argv[1]), sys.argv[2], sys.argv[3].split(",")
subject = sys.argv[4] if len(sys.argv) > 4 else "test"
msg = EmailMessage()
msg["From"] = "Sender <%s>" % mail_from
msg["To"] = ", ".join(rcpts)
msg["Subject"] = subject
msg["Date"] = formatdate()
msg["Message-ID"] = make_msgid(domain=mail_from.split("@")[1])
msg.set_content("Body of %s.\n" % subject)
start = time.time()
try:
    with smtplib.SMTP("127.0.0.1", port, timeout=120) as smtp:
        greeted = time.time() - start
        try:
            smtp.sendmail(mail_from, rcpts, msg.as_bytes())
            reply = "250 (accepted)"
        except smtplib.SMTPResponseException as e:
            reply = "%d %s" % (e.smtp_code, e.smtp_error.decode("utf8", "replace"))
        except smtplib.SMTPRecipientsRefused as e:
            reply = "refused: %s" % e.recipients
    print("%s: greeting after %.1f s, reply after %.1f s: %s" % (subject, greeted, time.time() - start, reply))
except Exception as e:
    print("%s: failed after %.1f s: %r" % (subject, time.time() - start, e))
