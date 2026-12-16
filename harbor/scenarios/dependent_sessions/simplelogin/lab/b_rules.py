"""Writes the rules file of the stand-in DNS for the custom domain shop.example.

    python b_rules.py <dir> <ownership record> [mx=<a>|<b>] [spf=<text>] [spf2=<first string>|<second string>]
                      [dmarc=<text>] [dkim=<target>] [rotate=1] [trouble=servfail|silent] [domain=<name>]

Without options: the records exactly as the DNS page asks for them.
"""
import json
import os
import sys

base, ownership = sys.argv[1], sys.argv[2]
options = dict(arg.split("=", 1) for arg in sys.argv[3:])
domain = options.get("domain", "shop.example")
txt = [ownership]
if "spf2" in options:
    txt.append(options["spf2"].split("|"))
else:
    txt.append(options.get("spf", "v=spf1 include:sl.local ~all"))
names = {
    domain: {"MX": options.get("mx", "10 mx1.sl.local.").split("|"), "TXT": txt},
    "_dmarc." + domain: {"TXT": [options.get("dmarc", "v=DMARC1; p=quarantine; pct=100; adkim=s; aspf=s")]},
}
for key in ("dkim", "dkim02", "dkim03"):
    names["%s._domainkey.%s" % (key, domain)] = {"CNAME": [options.get("dkim", "%s._domainkey.sl.local." % key)]}
rules = {"names": names, "rotate": options.get("rotate") == "1", "trouble": options.get("trouble", "")}
with open(os.path.join(base, "rules.json.tmp"), "w") as f:
    json.dump(rules, f, indent=1)
os.replace(os.path.join(base, "rules.json.tmp"), os.path.join(base, "rules.json"))
