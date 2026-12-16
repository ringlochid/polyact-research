"""Operations for the partner-event tests, done the way the application does them.

    python c_ops.py setup                     the partner, and a user linked to it; prints the user
    python c_ops.py create <alias>            the linked user creates an alias
    python c_ops.py disable <alias>           ... switches it off
    python c_ops.py enable <alias>            ... and on
    python c_ops.py delete <alias>            ... deletes it
    python c_ops.py rows                      the sync_event rows: id, what the event is, taken or not, retry count
    python c_ops.py age <minutes> [id ...]    make the rows (all, or the ones given) that much older
    python c_ops.py received <dir> [first]    what the stand-in receiver got, one line a request, and its answer
    python c_ops.py state <alias>             whether the alias is switched on in the database
"""
import os
import sys

import arrow

from app import alias_utils
from app.db import Session
from app.events.generated import event_pb2
from app.models import Alias, Partner, PartnerUser, SyncEvent, User
from server import create_light_app


def describe(content: bytes) -> str:
    event = event_pb2.Event.FromString(content)
    kind = event.content.WhichOneof("content")
    inner = getattr(event.content, kind)
    fields = {f.name: v for f, v in inner.ListFields()}
    if kind == "alias_status_change":
        return "%s switched %s" % (fields.get("email"), "ON" if fields.get("enabled") else "OFF")
    return "%s %s" % (kind, fields.get("email", ""))


with create_light_app().app_context():
    op = sys.argv[1]
    if op == "setup":
        partner = Partner.get_by(name="Proton")
        if not partner:
            partner = Partner.create(name="Proton", contact_email="partner@proton.test", flush=True)
        user = User.get_by(email="linked@mailbox-one.test")
        if not user:
            user = User.create(email="linked@mailbox-one.test", password="password", name="Linked", activated=True, flush=True)
            PartnerUser.create(partner_id=partner.id, user_id=user.id, external_user_id="ext-1001", flush=True)
        Session.commit()
        print("user", user.id, user.email, "linked to partner", partner.name)
    elif op == "rows":
        rows = SyncEvent.order_by(SyncEvent.id).all()
        for row in rows:
            print("sync_event %d: %s | taken %s | retry_count %d" % (row.id, describe(row.content), "yes" if row.taken_time else "no", row.retry_count))
        print("sync_event rows:", len(rows))
    elif op == "age":
        minutes = int(sys.argv[2])
        ids = [int(i) for i in sys.argv[3:]]
        for row in SyncEvent.all():
            if ids and row.id not in ids:
                continue
            row.created_at = row.created_at.shift(minutes=-minutes)
            if row.taken_time:
                row.taken_time = row.taken_time.shift(minutes=-minutes)
        Session.commit()
    elif op == "received":
        folder = os.path.join(sys.argv[2], "events")
        answered = {}
        with open(os.path.join(sys.argv[2], "hook.log")) as f:
            for line in f:
                words = line.split()
                if len(words) > 5 and words[1] == "request" and words[3].startswith("("):
                    answered[int(words[2])] = " ".join(words[5:])
        first = int(sys.argv[3]) if len(sys.argv) > 3 else 1
        for name in sorted(os.listdir(folder)):
            n = int(name.split(".")[0])
            if n < first:
                continue
            with open(os.path.join(folder, name), "rb") as f:
                print("request %d: %s | answered: %s" % (n, describe(f.read()), answered.get(n, "?")))
    elif op == "state":
        print("state: %s is %s in the database" % (sys.argv[2], "ON" if Alias.get_by(email=sys.argv[2]).enabled else "OFF"))
    else:
        user = User.get_by(email="linked@mailbox-one.test")
        address = sys.argv[2]
        if op == "create":
            Alias.create(user_id=user.id, email=address, mailbox_id=user.default_mailbox_id, flush=True)
            Session.commit()
        elif op in ("disable", "enable"):
            alias_utils.change_alias_status(Alias.get_by(email=address), enabled=op == "enable", commit=True)
        elif op == "delete":
            alias_utils.delete_alias(Alias.get_by(email=address), user)
            Session.commit()
        print(op, address, "at", arrow.utcnow().format("HH:mm:ss"))
