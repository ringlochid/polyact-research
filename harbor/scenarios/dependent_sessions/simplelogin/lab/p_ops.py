"""Operations for the PGP tests, done with the application's own code.

    python p_ops.py setup                          a premium user with mailboxes box1..box10@mailbox-pgp.test, one
                                                   alias each (pgp1..pgp10@sl.local)
    python p_ops.py save <n>[,<n>...] <public key file>
                                                   what the dashboard does when the owner saves a key for mailbox n
                                                   (for several mailboxes: the same key for each, one after the other)
    python p_ops.py same <n> <public key file>     whether the key text saved for mailbox n is this file's
    python p_ops.py show                           each mailbox's stored fingerprint and whether PGP is switched on
    python p_ops.py subject <n> <text>             set the mailbox's generic subject (the "hide subject" option)
    python p_ops.py rows                           the service's record (email_log) of every forward to these mailboxes
    python p_ops.py api <n>                        what the API reports about PGP for alias n
    python p_ops.py nightly                        the nightly check of the stored keys (part of cron.py -j sanity_check)
"""
import sys

from app.db import Session
from app.models import Alias, EmailLog, Mailbox, User
from app.pgp_utils import PGPException, load_public_key_and_check
from server import create_light_app

with create_light_app().app_context():
    op = sys.argv[1]
    if op == "setup":
        user = User.get_by(email="pgp-owner@mailbox-pgp.test")
        if not user:
            user = User.create(email="pgp-owner@mailbox-pgp.test", password="password", name="PGP", activated=True, flush=True)
            user.lifetime = True
        for n in range(1, 11):
            address = "box%d@mailbox-pgp.test" % n
            mailbox = Mailbox.get_by(email=address)
            if not mailbox:
                mailbox = Mailbox.create(user_id=user.id, email=address, verified=True, flush=True)
            if not Alias.get_by(email="pgp%d@sl.local" % n):
                Alias.create(user_id=user.id, email="pgp%d@sl.local" % n, mailbox_id=mailbox.id, flush=True)
        Session.commit()
        print("user", user.id, "premium:", user.is_premium())
    elif op == "save":
        with open(sys.argv[3]) as f:
            key = f.read()
        for number in sys.argv[2].split(","):
            mailbox = Mailbox.get_by(email="box%s@mailbox-pgp.test" % number)
            try:
                fingerprint = load_public_key_and_check(key)
            except PGPException as e:
                print("save %s: REFUSED (%s)" % (number, e))
            else:
                mailbox.pgp_public_key = key
                mailbox.pgp_finger_print = fingerprint
                mailbox.disable_pgp = False
                Session.commit()
                print("save %s: accepted, fingerprint ...%s" % (number, fingerprint[-8:]))
    elif op == "same":
        mailbox = Mailbox.get_by(email="box%s@mailbox-pgp.test" % sys.argv[2])
        with open(sys.argv[3]) as f:
            key = f.read()
        print("same: the key text saved for mailbox %s is %s" % (sys.argv[2], "this copy" if mailbox.pgp_public_key == key else "ANOTHER copy"))
    elif op == "show":
        for mailbox in Mailbox.filter(Mailbox.email.like("box%@mailbox-pgp.test")).order_by(Mailbox.id).all():
            print("%s: key %s, pgp on: %s" % (mailbox.email, ("..." + mailbox.pgp_finger_print[-8:]) if mailbox.pgp_finger_print else None, mailbox.pgp_enabled()))
    elif op == "subject":
        mailbox = Mailbox.get_by(email="box%s@mailbox-pgp.test" % sys.argv[2])
        mailbox.generic_subject = sys.argv[3]
        Session.commit()
        print("subject: mailbox %s now has the generic subject %r" % (sys.argv[2], mailbox.generic_subject))
    elif op == "rows":
        boxes = {m.id: m.email for m in Mailbox.filter(Mailbox.email.like("box%@mailbox-pgp.test")).all()}
        columns = [c.name for c in EmailLog.__table__.columns if c.name not in ("id", "created_at", "updated_at", "user_id", "contact_id", "alias_id", "mailbox_id", "message_id", "sl_message_id")]
        print("columns compared:", ", ".join(columns))
        for row in EmailLog.filter(EmailLog.mailbox_id.in_(list(boxes))).order_by(EmailLog.id).all():
            print("email_log for %s: %s" % (boxes[row.mailbox_id], " ".join("%s=%s" % (c, getattr(row, c)) for c in columns)))
    elif op == "api":
        alias = Alias.get_by(email="pgp%s@sl.local" % sys.argv[2])
        print("api: %s support_pgp=%s (the value GET /api/aliases/<id> reports), disable_pgp=%s" % (alias.email, alias.mailbox_support_pgp(), alias.disable_pgp))
    elif op == "nightly":
        from cron import check_mailbox_valid_pgp_keys

        check_mailbox_valid_pgp_keys()
        print("nightly check done")
