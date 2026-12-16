# A1: what a capture written with wrpcap keeps when it is read back. Leaves the rig's files in /tmp/rig for A2.
import os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *

D = "/tmp/rig"; os.makedirs(D, exist_ok=True)
e1 = Ether(src="02:00:00:00:00:01", dst="02:00:00:00:00:02")/IP(src="10.0.0.1", dst="10.0.0.2")/UDP(sport=1111, dport=2222)/b"probe-one"
e2 = Ether(src="02:00:00:00:00:01", dst="02:00:00:00:00:02")/IP(src="10.0.0.1", dst="10.0.0.2")/TCP(sport=1112, dport=80, flags="S")
i1 = IP(src="10.0.0.3", dst="10.0.0.4")/UDP(sport=3333, dport=4444)/b"layer-three"
e1.time = 1700000000.123456789; e2.time = 1700000001.25; i1.time = 1700000002.5
linktype = lambda f: struct.unpack("<I", open(f, "rb").read()[20:24])[0]
magic = lambda f: open(f, "rb").read(4).hex()

print("== E1: frames that all start with Ethernet, written and read back")
print("  assigned: e1.time = 1700000000.123456789 (a float: %r), e2.time = 1700000001.25" % e1.time)
f = D + "/run1.pcap"; wrpcap(f, [e1, e2]); r = rdpcap(f)
print("  file: %d bytes, magic %s, link type %d" % (os.path.getsize(f), magic(f), linktype(f)))
show("read back", r)
print("  bytes identical to what was written:", [bytes(a) == bytes(b) for a, b in zip([e1, e2], r)])
print("  type of .time before writing: %s; after reading: %s (%r)" % (type(e1.time).__name__, type(r[0].time).__name__, r[0].time))

print("== E2: a list whose packets do not all start with the same layer, an Ethernet frame first")
f = D + "/mixed-ether-first.pcap"; wrpcap(f, [e1, i1, e2])
print("  file: link type %d" % linktype(f)); show("read back", rdpcap(f))
print("  the second packet as written:", i1.summary()); print("  the second packet as read:   ", rdpcap(f)[1].summary(), "| layers", layers(rdpcap(f)[1]))

print("== E3: the same packets, the layer-3 packet first")
f = D + "/mixed-ip-first.pcap"; wrpcap(f, [i1, e1, e2])
print("  file: link type %d" % linktype(f)); show("read back", rdpcap(f))

print("== E4: nano=True")
f = D + "/run1-nano.pcap"; wrpcap(f, [e1, e2], nano=True); r = rdpcap(f)
print("  file: magic %s" % magic(f)); show("read back", r)
print("  assigned 1700000000.123456789; the float holds %.9f; read back %s" % (e1.time, r[0].time))
from scapy.utils import EDecimal
e1d = e1.copy(); e1d.time = EDecimal("1700000000.123456789")
f2 = D + "/run1-nano-decimal.pcap"; wrpcap(f2, [e1d], nano=True); print("  the same time assigned as EDecimal('1700000000.123456789'), nano=True: read back %s" % rdpcap(f2)[0].time)

print("== E4b: the simulator's stamps: 1733097600 + k + random.random() for k = 0, 1, 2, right after random.seed(11)")
import random
random.seed(11)
lp = []
for k in range(3):
    p = Ether(src="02:00:00:00:00:01", dst="02:00:00:00:00:02")/IP(src="10.0.0.1", dst="10.0.0.2")/UDP(sport=1200 + k, dport=2222)/b"simulated"; p.time = 1733097600 + k + random.random(); lp.append(p)
print("  the stamps, as floats: %s" % [repr(p.time) for p in lp])
f = D + "/sim-stamps.pcap"; wrpcap(f, lp); print("  default file, read back:  %s" % [str(p.time) for p in rdpcap(f)])
f = D + "/sim-stamps-nano.pcap"; wrpcap(f, lp, nano=True); print("  nano=True file, read back: %s" % [str(p.time) for p in rdpcap(f)])

print("== E5: a packet that was never given a time")
p = Ether()/IP(src="10.0.0.1", dst="10.0.0.2")/UDP(sport=1, dport=2)
import time as _t; before = _t.time(); f = D + "/notime.pcap"; wrpcap(f, [p]); t = float(rdpcap(f)[0].time)
print("  read back with a time within %d second(s) of the moment the packet object was made" % round(abs(t - before)))
