# B2: sniff(offline=..., filter=...) on the rig's files (chain A): the filter is run by tcpdump. Uses the files the
# first chain left in /tmp/rig and the way of reading of B1.
import os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *

D = "/tmp/rig"
need = ["run1.pcap", "run1-nano.pcap", "day.pcap", "day-cut.pcap", "day.pcap.gz"]
missing = [n for n in need if not os.path.exists(D + "/" + n)]
if missing:
    print("(files of the first chain are not there: %s; run a1.py, a2.py, a3.py first)" % missing); sys.exit(1)
def what(p):
    return p.sport if hasattr(p, "sport") else "?"
def both(label, path, flt="udp"):
    print("  " + label)
    for f in (None, flt):
        try:
            r = sniff(offline=path, filter=f) if f else sniff(offline=path)
            print("     %-22s -> %d packets, source ports %s, lengths %s" % ("filter=%r" % f if f else "no filter", len(r), [what(p) for p in r], [len(p) for p in r]))
        except Exception as ex:
            print("     %-22s -> %s: %s" % ("filter=%r" % f, type(ex).__name__, str(ex)[:100]))

print("== E1: how the filter is applied")
print("  tcpdump in the container: %s" % subprocess.run(["tcpdump", "--version"], capture_output=True, text=True).stderr.split("\n")[0])
both("run1.pcap (two Ethernet frames, UDP then TCP)", D + "/run1.pcap")
try:
    sniff(offline=D + "/run1.pcap", filter="udp prot 2222")
except Exception as ex:
    print("  a filter with a mistake in it ('udp prot 2222') -> %s: %s" % (type(ex).__name__, ex))
print("== E2: the day's file, with the appended layer-3 packet (UDP, source port 3003) and the run appended with nano=True")
both("day.pcap", D + "/day.pcap")
both("day.pcap, filter for the appended packet's port", D + "/day.pcap", "udp port 4444")
print("== E3: the day's file cut inside its last packet (a UDP packet, source port 2004)")
both("day-cut.pcap", D + "/day-cut.pcap")
print("== E4: a file with nanosecond times")
both("run1-nano.pcap", D + "/run1-nano.pcap")
plain = sniff(offline=D + "/run1-nano.pcap"); flt = sniff(offline=D + "/run1-nano.pcap", filter="udp")
print("  time of the UDP packet read without a filter: %s; read with filter=\"udp\": %s" % (plain[0].time, flt[0].time))
lp = sniff(offline=D + "/sim-stamps-nano.pcap"); lf = sniff(offline=D + "/sim-stamps-nano.pcap", filter="udp"); ld = sniff(offline=D + "/sim-stamps.pcap")
print("  the simulator's stamps (sim-stamps-nano.pcap of the first question): without a filter %s; with filter=\"udp\" %s; the same stamps in the file written with the defaults: %s" % ([str(p.time) for p in lp], [str(p.time) for p in lf], [str(p.time) for p in ld]))
print("== E5: a gzip file")
both("day.pcap.gz", D + "/day.pcap.gz")
print("  what tcpdump itself says about that file: %s" % subprocess.run(["tcpdump", "-r", D + "/day.pcap.gz"], capture_output=True, text=True).stderr.strip().split("\n")[-1])
print("== E6: the same through lfilter instead of filter")
for name in ("day.pcap", "day-cut.pcap", "day.pcap.gz"):
    r = sniff(offline=D + "/" + name, lfilter=lambda p: UDP in p)
    print("  %-14s lfilter=UDP -> %d packets, source ports %s" % (name, len(r), [what(p) for p in r]))
