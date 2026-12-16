"""Helpers of the reference scripts of the scapy session: scapy's warnings on standard output (so that they stand
where they happen), and a few printing helpers."""
import logging
import sys
import warnings

warnings.filterwarnings("ignore")
from scapy.all import *  # noqa: E402,F401,F403
from scapy.error import log_runtime, log_loading, log_interactive  # noqa: E402

for logger in (log_runtime, log_loading, log_interactive, logging.getLogger("scapy")):
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
handler = logging.StreamHandler(sys.stdout)
handler.setFormatter(logging.Formatter("    scapy says: %(levelname)s: %(message)s"))
logging.getLogger("scapy").addHandler(handler)
logging.getLogger("scapy").setLevel(logging.WARNING)
conf.warning_threshold = 0  # every warning is shown, also when it repeats within five seconds


def layers(p):
    out = []
    while p is not None and not isinstance(p, NoPayload):
        out.append(type(p).__name__)
        p = p.payload
    return "/".join(out)


def line(p):
    return "%-58s time %s  len %d wirelen %s" % (p.summary()[:58], p.time, len(p), getattr(p, "wirelen", None))


def show(tag, pkts):
    print("  %s: %d packets" % (tag, len(pkts)))
    for p in pkts:
        print("     " + line(p))
