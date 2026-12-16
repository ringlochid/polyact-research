"""Operations for the tests of mail on a custom domain.

    python b2_ops.py alias <address>            the custom-domain user gets this alias (delivering to its mailbox)
    python b2_ops.py reverse <alias> <sender>   the reverse alias the owner writes to, to answer <sender>
    python b2_ops.py pgp <public key file>      save a PGP key for the user's mailbox, as the dashboard does
"""
import sys

from app.db import Session
from app.models import Alias, Contact, Mailbox, User
from app.pgp_utils import load_public_key_and_check
from server import create_light_app

with create_light_app().app_context():
    user = User.get_by(email="domains@mailbox-one.test")
    op = sys.argv[1]
    if op == "alias":
        if not Alias.get_by(email=sys.argv[2]):
            Alias.create(user_id=user.id, email=sys.argv[2], mailbox_id=user.default_mailbox_id, flush=True)
            Session.commit()
        alias = Alias.get_by(email=sys.argv[2])
        print("alias", alias.email, "custom domain:", alias.custom_domain.domain if alias.custom_domain else None)
    elif op == "reverse":
        alias = Alias.get_by(email=sys.argv[2])
        contact = Contact.get_by(alias_id=alias.id, website_email=sys.argv[3])
        print("reverse", contact.reply_email)
    elif op == "pgp":
        mailbox = Mailbox.get(user.default_mailbox_id)
        with open(sys.argv[2]) as f:
            mailbox.pgp_public_key = f.read()
        mailbox.pgp_finger_print = load_public_key_and_check(mailbox.pgp_public_key)
        Session.commit()
        print("pgp key saved for", mailbox.email)
