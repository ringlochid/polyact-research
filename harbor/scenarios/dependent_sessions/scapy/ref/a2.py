# A2: appending to capture files (wrpcap(..., append=True)). Works on the rig's files of A1; leaves the day's file
# /tmp/rig/day.pcap, with everything that was appended to it, for A3 and B2.
import os, shutil, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *

D = "/tmp/rig"
if not os.path.exists(D + "/run1.pcap"):
    print("(the files of the first question are not there: run a1.py first)"); sys.exit(1)
def eth(n, t, proto="udp"):
    l4 = UDP(sport=2000 + n, dport=2222)/(b"run-%d" % n) if proto == "udp" else TCP(sport=2000 + n, dport=80, flags="S")
    p = Ether(src="02:00:00:00:00:01", dst="02:00:00:00:00:02")/IP(src="10.0.0.1", dst="10.0.0.2")/l4; p.time = t; return p
def ip3(n, t):
    p = IP(src="10.0.0.3", dst="10.0.0.4")/UDP(sport=3000 + n, dport=4444)/(b"layer-three-%d" % n); p.time = t; return p
linktype = lambda f: struct.unpack("<I", open(f, "rb").read()[20:24])[0]
magic = lambda f: open(f, "rb").read(4).hex()
day = D + "/day.pcap"; shutil.copy(D + "/run1.pcap", day)

print("== E1: the day's file starts as run 1 (Ethernet frames, microsecond times); a run of the same kind is appended")
wrpcap(day, [eth(1, 1700000010.25), eth(2, 1700000011.5, "tcp")], append=True)
print("  file: magic %s, link type %d" % (magic(day), linktype(day))); show("read back", rdpcap(day))

print("== E2: a run recorded at layer 3 is appended (packets that start with IP)")
wrpcap(day, [ip3(3, 1700000020.25)], append=True)
print("  (nothing was printed by scapy between the two lines above and this one)")
print("  file: link type %d" % linktype(day)); r = rdpcap(day); show("read back", r)
print("  the appended packet as written: %s" % ip3(3, 0).summary()); print("  the appended packet as read:    %s | layers %s" % (r[-1].summary(), layers(r[-1])))

print("== E3: a run of the simulator is appended with nano=True (the file has microsecond times): one packet stamped 1700000030 + random.random() right after random.seed(11)")
import random
random.seed(11); t = 1700000030 + random.random()
wrpcap(day, [eth(4, t)], append=True, nano=True)
r = rdpcap(day); print("  file: magic %s" % magic(day)); print("  assigned time %r; read back: %s" % (t, r[-1].time)); print("     " + line(r[-1]))

print("== E4: the other way round: a file with nanosecond times, a run appended without nano")
nday = D + "/day-nano.pcap"; shutil.copy(D + "/run1-nano.pcap", nday)
wrpcap(nday, [eth(5, 1700000040.25)], append=True)
r = rdpcap(nday); print("  file: magic %s" % magic(nday)); print("  assigned time 1700000040.25; read back: %s" % r[-1].time); print("     " + line(r[-1]))

print("== E5: append to a file that is not there yet, and to a gzip file")
f = D + "/fresh.pcap"
if os.path.exists(f): os.remove(f)
wrpcap(f, [eth(6, 1700000050.0)], append=True); print("  fresh.pcap after an append to no file: magic %s, link type %d, %d packet(s)" % (magic(f), linktype(f), len(rdpcap(f))))
g = D + "/run.pcap.gz"; wrpcap(g, [eth(7, 1700000060.0)], gz=True); wrpcap(g, [eth(8, 1700000061.0)], append=True, gz=True)
print("  run.pcap.gz after gz=True and an append with gz=True: %d packets: %s" % (len(rdpcap(g)), [p.sport for p in rdpcap(g)]))
wrpcap(g, [eth(9, 1700000062.0)], append=True)
try:
    r = rdpcap(g); print("  after one more append without gz=True: %d packets: %s" % (len(r), [p.sport for p in r]))
except Exception as ex:
    print("  after one more append without gz=True, reading fails: %s: %s" % (type(ex).__name__, ex))
print("== E6: the day's file as it is left")
show("day.pcap", rdpcap(day))
