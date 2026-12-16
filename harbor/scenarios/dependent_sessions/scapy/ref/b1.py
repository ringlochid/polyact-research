# B1: reading captures back with sniff(offline=...): count, lfilter, stop_filter, timeout, prn and store, several
# files. Files of its own in /tmp/night; nothing of the rig is used.
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *

D = "/tmp/night"; os.makedirs(D, exist_ok=True)
def mk(n, t):
    l4 = UDP(sport=1000 + n, dport=2222)/(b"payload-%d" % n) if n % 2 == 0 else TCP(sport=1000 + n, dport=80, flags="S")
    p = Ether(src="02:00:00:00:00:01", dst="02:00:00:00:00:02")/IP(src="10.0.0.1", dst="10.0.0.2")/l4; p.time = t; return p
pk = [mk(i, 1700000000 + i) for i in range(10)]
f = D + "/ten.pcap"; wrpcap(f, pk)
ids = lambda r: [p.sport - 1000 for p in r]
print("the capture: ten packets, numbered 0 to 9 by their source port, one per second of packet time; even numbers are UDP, odd numbers TCP")

print("== E1: count, lfilter, and both")
print("  count=3                        ->", ids(sniff(offline=f, count=3)))
print("  lfilter=UDP                    ->", ids(sniff(offline=f, lfilter=lambda p: UDP in p)))
print("  lfilter=UDP, count=3           ->", ids(sniff(offline=f, lfilter=lambda p: UDP in p, count=3)))
print("== E2: stop_filter, alone and with lfilter")
print("  stop_filter: packet 4          ->", ids(sniff(offline=f, stop_filter=lambda p: p.sport == 1004)))
print("  stop_filter: packet 4, lfilter=UDP ->", ids(sniff(offline=f, stop_filter=lambda p: p.sport == 1004, lfilter=lambda p: UDP in p)))
print("  stop_filter: packet 4, lfilter=TCP ->", ids(sniff(offline=f, stop_filter=lambda p: p.sport == 1004, lfilter=lambda p: TCP in p)))
print("== E3: timeout")
t0 = time.time(); r = sniff(offline=f, timeout=2); print("  timeout=2 on a capture that spans 9 seconds of packet time -> %d packets" % len(r))
print("  (the call took well under a second: %s)" % (time.time() - t0 < 1))
print("== E4: prn and store")
seen = []
r = sniff(offline=f, prn=lambda p: seen.append(p.sport - 1000), store=False); print("  store=False: the call returned %d packets; prn was called for %s" % (len(r), seen))
r = sniff(offline=f, prn=lambda p: "line for packet %d" % (p.sport - 1000) if p.sport == 1002 else None, count=4); print("  (the line above was printed by sniff itself: what prn returns is printed when it is not None)")
print("== E4b: a sample for the slow pass: lfilter=lambda p: random.random() < 0.3 after random.seed(2025)")
import random
random.seed(2025); print("  without count  ->", ids(sniff(offline=f, lfilter=lambda p: random.random() < 0.3)))
random.seed(2025); print("  with count=2   ->", ids(sniff(offline=f, lfilter=lambda p: random.random() < 0.3, count=2)))
print("== E5: several files in one call")
late = D + "/late.pcap"; early = D + "/early.pcap"; wrpcap(late, pk[5:]); wrpcap(early, pk[:5])
print("  early.pcap holds packets 0-4, late.pcap packets 5-9")
print("  offline=[early, late] ->", ids(sniff(offline=[early, late])))
print("  offline=[late, early] ->", ids(sniff(offline=[late, early])))
three = D + "/three.pcap"; wrpcap(three, pk[:3])
print("  offline=[three (packets 0-2), late (5-9)] ->", ids(sniff(offline=[three, late])))
r = sniff(offline=[late, early]); print("  sorted by time afterwards ->", ids(sorted(r, key=lambda p: p.time)))
print("  where each packet came from (sniffed_on):", sorted({str(p.sniffed_on) for p in r}))
