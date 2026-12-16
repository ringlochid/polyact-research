# A3: capture files that end too early, read with rdpcap, PcapReader and sniff(offline=...). Works on the day's
# file that A2 left; leaves /tmp/rig/day-cut.pcap for B2.
import gzip, os, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *

D = "/tmp/rig"; day = D + "/day.pcap"
if not os.path.exists(day):
    print("(the day's file of the second question is not there: run a1.py and a2.py first)"); sys.exit(1)
data = open(day, "rb").read()
full = rdpcap(day)
print("== E1: the day's file, whole: %d bytes, %d packets" % (len(data), len(full)))
show("read", full)
last = len(bytes(full[-1]))
def readers(path):
    for how in ("rdpcap", "PcapReader", "sniff(offline=)"):
        try:
            if how == "rdpcap": r = rdpcap(path)
            elif how == "PcapReader": r = [p for p in PcapReader(path)]
            else: r = sniff(offline=path)
            tail = "; last packet: len %d, wirelen %s, %s" % (len(r[-1]), r[-1].wirelen, r[-1].summary()[:44]) if len(r) else ""
            print("    %-16s -> no error, %d packets%s" % (how, len(r), tail))
        except Exception as ex:
            print("    %-16s -> %s: %s" % (how, type(ex).__name__, str(ex)[:90]))

print("== E2: the file ends inside the data of its last packet (the last 12 bytes are missing)")
cut = D + "/day-cut.pcap"; open(cut, "wb").write(data[:-12]); readers(cut)
r = rdpcap(cut); show("the cut file, read with rdpcap", r)
print("  the first five packets of the cut file read the same as those of the whole file (summary, time, length): %s" % all(line(a) == line(b) for a, b in zip(full[:5], r[:5])))
print("  whole file, last packet:  " + line(full[-1])); print("  cut file, last packet:    " + line(r[-1]))
print("  packets of the cut file whose len differs from their wirelen: %s" % [i for i, p in enumerate(r) if len(p) != p.wirelen])
print("  the time of the last packet: from the whole file %s, from the cut copy %s" % (full[-1].time, rdpcap(D + "/day-cut.pcap")[-1].time if os.path.exists(D + "/day-cut.pcap") else rdpcap(cut)[-1].time))
print("== E3: the file ends inside the header of its last record (8 of its 16 bytes are there)")
c2 = D + "/day-cut2.pcap"; open(c2, "wb").write(data[:-(last + 8)]); readers(c2)
print("== E4: the file ends inside the file header (10 of its 24 bytes), and an empty file")
c3 = D + "/day-cut3.pcap"; open(c3, "wb").write(data[:10]); readers(c3)
c4 = D + "/empty.pcap"; open(c4, "wb").close(); print("  empty file:"); readers(c4)
print("== E5: a gzip file that ends too early")
g = D + "/day.pcap.gz"; open(g, "wb").write(gzip.compress(data)); gz = open(g, "rb").read()
print("  whole gzip file:"); readers(g)
gc = D + "/day-cut.pcap.gz"; open(gc, "wb").write(gz[:-20]); print("  the last 20 bytes of the gzip file missing:"); readers(gc)
print("== E6: the cut file written out again")
out = D + "/day-rewritten.pcap"; wrpcap(out, rdpcap(cut)); r2 = rdpcap(out)
print("  rewritten with wrpcap and read again: %d packets; last packet: len %d, wirelen %s" % (len(r2), len(r2[-1]), r2[-1].wirelen))
print("== E7: the rig comes back up and appends its next run (two Ethernet frames, source ports 5000 and 5001) to a copy that ended early")
def run2():
    out = []
    for k in range(2):
        p = Ether(src="02:00:00:00:00:01", dst="02:00:00:00:00:02")/IP(src="10.0.0.1", dst="10.0.0.2")/UDP(sport=5000 + k, dport=9000)/Raw(b"next run %d " % k * 4)
        p.time = 1700000900 + k
        out.append(p)
    return out
for label, cut_at in (("ends inside the data of its last packet (the last 12 bytes missing)", len(data) - 12), ("ends inside the header of its last record (8 of its 16 bytes there)", len(data) - (last + 8)), ("ends at a record boundary (the last record missing)", len(data) - (last + 16))):
    f = D + "/day-cut-then-appended.pcap"; open(f, "wb").write(data[:cut_at])
    before = rdpcap(f)
    try:
        wrpcap(f, run2(), append=True); note = "the append raised nothing"
    except Exception as ex:
        note = "the append raised %s: %s" % (type(ex).__name__, ex)
    print("  a copy that %s: %d packets before the append; %s" % (label, len(before), note))
    print("    before, last packet: " + line(before[-1]))
    for how in ("rdpcap", "PcapReader"):
        try:
            r = rdpcap(f) if how == "rdpcap" else list(PcapReader(f))
            print("    %s after the append -> no error, %d packets" % (how, len(r)))
        except Exception as ex:
            print("    %s after the append -> %s: %s" % (how, type(ex).__name__, str(ex)[:90])); r = None
    if r is not None:
        for p in r[len(before) - 1:]:
            print("       " + line(p))
    print("    packets with source port 5000 or 5001 among them: %d" % sum(1 for p in r if UDP in p and p[UDP].sport in (5000, 5001)))
os.remove(D + "/day-cut-then-appended.pcap")
