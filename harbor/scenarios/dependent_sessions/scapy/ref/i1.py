# I1: field values that are drawn anew (RandShort and the like, fuzz()): when is a value fixed? Nothing of the other
# questions is used.
import os, random, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *

D = "/tmp/probe"; os.makedirs(D, exist_ok=True)
p = Ether(src="02:00:00:00:00:01", dst="02:00:00:00:00:02")/IP(src="10.0.0.1", dst="10.0.0.2")/UDP(sport=RandShort(), dport=9000)/b"probe"
sp = lambda b: int.from_bytes(bytes(b)[34:36], "big")
print("the probe: Ether/IP/UDP(sport=RandShort(), dport=9000)/b'probe'")
print("== E1: looking at the field and building")
print("  p.sport is a %s; int(p.sport) three times: %s" % (type(p.sport).__name__, len({int(p.sport) for _ in range(3)}) > 1 and "three different numbers" or "the same number"))
vals = [sp(p) for _ in range(5)]; print("  bytes(p) five times, the source port in the bytes: %d different values out of 5" % len(set(vals)))
print("  p.summary() twice gives the same line: %s" % (p.summary() == p.summary()))
print("== E2: what the log, the wire and the capture file would hold")
logged = int(p.sport); sent = sp(p); f = D + "/probe.pcap"; wrpcap(f, [p]); stored = rdpcap(f)[0].sport
print("  three uses of the same packet object (int(p.sport) for the log, bytes(p) for the wire, wrpcap(p) for the file) gave three equal ports: %s" % (logged == sent == stored))
wrpcap(f, [p, p, p]); print("  wrpcap of [p, p, p]: %d different source ports in the file" % len({x.sport for x in rdpcap(f)}))
print("== E3: copies")
c = p.copy(); print("  p.copy(): bytes(c) twice gives the same port: %s" % (sp(c) == sp(c)))
import copy as _copy
d = _copy.deepcopy(p); print("  copy.deepcopy(p): bytes twice gives the same port: %s" % (sp(d) == sp(d)))
print("== E4: ways that fix the value")
q = Ether(bytes(p)); print("  q = Ether(bytes(p)): q.sport is a %s; bytes(q) three times: %d value(s)" % (type(q.sport).__name__, len({sp(q) for _ in range(3)})))
r = p.copy(); r[UDP].sport = int(r[UDP].sport); print("  r.sport = int(r.sport): bytes(r) three times: %d value(s)" % len({sp(r) for _ in range(3)}))
print("== E5: the random seed")
random.seed(7); a = [sp(p) for _ in range(3)]; random.seed(7); b = [sp(p) for _ in range(3)]
print("  random.seed(7) before each of two runs of three builds: the two runs give the same three ports: %s; the three ports of one run are all different: %s" % (a == b, len(set(a)) == 3))
print("  the three source ports after random.seed(7), as built: %s" % a)
import subprocess
other = subprocess.run([sys.executable, "-c", "import random; from scapy.all import Ether, IP, UDP, RandShort; p = Ether(src='02:00:00:00:00:01', dst='02:00:00:00:00:02')/IP(src='10.0.0.1', dst='10.0.0.2')/UDP(sport=RandShort(), dport=9000)/b'probe'; random.seed(7); print([int.from_bytes(bytes(p)[34:36], 'big') for _ in range(3)])"], capture_output=True, text=True).stdout.strip()
print("  the same in a second Python process: %s" % other)
print("== E6: fuzz()")
fz = Ether(src="02:00:00:00:00:01", dst="02:00:00:00:00:02")/IP(src="10.0.0.1", dst="10.0.0.2")/fuzz(UDP(dport=9000))/b"probe"
print("  fuzz(UDP(dport=9000)): dport in three builds: %s; sport in three builds: %d different values" % (sorted({int.from_bytes(bytes(fz)[36:38], 'big') for _ in range(3)}), len({sp(fz) for _ in range(3)})))
print("== E7: a request and its answer")
req = IP(src="10.0.0.1", dst="10.0.0.2")/UDP(sport=RandShort(), dport=9000)/b"probe"
onwire = IP(bytes(req)); ans = IP(src="10.0.0.2", dst="10.0.0.1")/UDP(sport=9000, dport=onwire.sport)/b"reply"; ans = IP(bytes(ans))
print("  the answer to the bytes that went out, checked against the packet object that was sent: ans.answers(req) = %s" % bool(ans.answers(req)))
print("  checked against the bytes that went out: ans.answers(onwire) = %s" % bool(ans.answers(onwire)))
