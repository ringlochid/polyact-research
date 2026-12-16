"""The alias search of the dashboard and the API, run with the application's own query.

    python i_ops.py setup                 a user with a handful of aliases and notes
    python i_ops.py search <query> ...    for each query, the aliases the search returns
"""
import sys

from app.api.serializer import get_alias_infos_with_pagination_v3
from app.db import Session
from app.models import Alias, User
from server import create_light_app

ALIASES = [
    ("groceries", "Shopping at the farmers market"),
    ("sport", "running shoes order"),
    ("billing", "Invoices 2024"),
    ("bank_one", "bank: statements and cards"),
    ("bankxone", None),
    ("reading", "newsletter from The Economist"),
    ("trips", "travel-booking flights"),
    ("contact", "ask john.doe@example.com about the organization"),
]

with create_light_app().app_context():
    user = User.get_by(email="search@mailbox-one.test")
    if sys.argv[1] == "setup":
        if not user:
            user = User.create(email="search@mailbox-one.test", password="password", name="Search", activated=True, flush=True)
            user.lifetime = True
            for prefix, note in ALIASES:
                Alias.create(user_id=user.id, email="%s@sl.local" % prefix, mailbox_id=user.default_mailbox_id, note=note, flush=True)
            Session.commit()
        for alias in Alias.filter_by(user_id=user.id).order_by(Alias.id).all():
            print("alias %-22s note: %s" % (alias.email, alias.note))
    else:
        for query in sys.argv[2:]:
            found = get_alias_infos_with_pagination_v3(user, 0, query=query)
            print("search %-18r -> %s" % (query, sorted(info.alias.email.split("@")[0] for info in found) or "nothing"))
