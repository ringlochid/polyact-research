"""Operations for the custom-domain tests, done with the application's own code.

    python b_ops.py setup <domain>          a user with that custom domain (nothing verified yet); prints the records
                                            the DNS page asks the customer to set
    python b_ops.py check <domain> [what]   run the DNS page's checks (ownership mx spf dkim dmarc, or the ones named)
                                            and print each result with what the page would list as found
    python b_ops.py flags <domain>          the domain's verification flags and failed-check counter
    python b_ops.py nightly <domain>        what the nightly job does for this domain (cron.py check_custom_domain)
"""
import sys

from app import config
from app.custom_domain_validation import CustomDomainValidation
from app.db import Session
from app.models import CustomDomain, User
from server import create_light_app


def flags(domain: CustomDomain) -> str:
    return "ownership=%s mx=%s spf=%s dkim=%s dmarc=%s failed_checks=%d" % (
        domain.ownership_verified, domain.verified, domain.spf_verified, domain.dkim_verified, domain.dmarc_verified,
        domain.nb_failed_checks)


with create_light_app().app_context():
    op, name = sys.argv[1], sys.argv[2]
    validator = CustomDomainValidation(config.EMAIL_DOMAIN)
    domain = CustomDomain.get_by(domain=name)
    if op == "setup":
        user = User.get_by(email="domains@mailbox-one.test")
        if not user:
            user = User.create(email="domains@mailbox-one.test", password="password", name="Domains", activated=True, flush=True)
            user.lifetime = True
        if not domain:
            domain = CustomDomain.create(user_id=user.id, domain=name, flush=True)
        Session.commit()
        print("ownership TXT:", validator.get_ownership_verification_record(domain))
        print("MX:", ["%d %s" % (r.priority, r.domain) for r in validator.get_expected_mx_records(domain)])
        print("SPF TXT:", validator.get_expected_spf_record(domain))
        print("DKIM CNAME:", validator.get_dkim_records(domain))
        print("DMARC TXT at _dmarc:", "v=DMARC1; p=quarantine; pct=100; adkim=s; aspf=s")
    elif op == "check":
        wanted = sys.argv[3:] or ["ownership", "mx", "spf", "dkim", "dmarc"]
        for what in wanted:
            if what == "ownership":
                result = validator.validate_domain_ownership(domain)
                print("ownership:", "ok" if result.success else "FAILED, found %s" % result.errors)
            elif what == "mx":
                result = validator.validate_mx_records(domain)
                print("mx:", "ok" if result.success else "FAILED, found %s" % result.errors)
            elif what == "spf":
                result = validator.validate_spf_records(domain)
                print("spf:", "ok" if result.success else "FAILED, found %s" % result.errors)
            elif what == "dkim":
                errors = validator.validate_dkim_records(domain)
                print("dkim:", "ok" if not errors else "FAILED, found %s" % errors)
            elif what == "dmarc":
                result = validator.validate_dmarc_records(domain)
                print("dmarc:", "ok" if result.success else "FAILED, found %s" % result.errors)
        print("flags:", flags(CustomDomain.get_by(domain=name)))
    elif op == "flags":
        print("flags:", flags(domain))
    elif op == "nightly":
        from app.models import SentAlert
        from cron import check_single_custom_domain

        before = SentAlert.filter_by(user_id=domain.user_id).count()
        check_single_custom_domain(domain)
        sent = SentAlert.filter_by(user_id=domain.user_id).count() - before
        print("flags:", flags(CustomDomain.get_by(domain=name)))
        print("mail: %s" % ("the owner is sent a mail about the domain's DNS" if sent else "none"))
