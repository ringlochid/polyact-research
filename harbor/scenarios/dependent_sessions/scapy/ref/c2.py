# C2: what the corrected layer of C1 (/tmp/proto/msgproto.py) makes of input that is short or whose counts and
# lengths are wrong: handed to the layer directly, and arriving in a UDP datagram. Leaves the layer and the sample
# capture as they are.
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *

D = "/tmp/proto"
if not os.path.exists(D + "/msgproto.py"):
    print("(the corrected layer of the question before is not there: run c1.py first)"); sys.exit(1)
sys.path.insert(0, D)
import msgproto as F
good = bytes(F.Msg(recs=[F.Rec(kind=1, data=b"alpha"), F.Rec(kind=2, data=b"be"), F.Rec(kind=3, data=b"gamma!")]))
print("a well-formed message with three records: %s (%d bytes)" % (good.hex(), len(good)))
print("its header is 5 bytes: magic (2), count (1), total (2)")
def direct(data):
    x = F.Msg(data)
    return "no error; count %s, total %s, records %s, after them: %r" % (x.count, x.total, [(r.kind, r.len, bytes(r.data)) for r in x.recs], bytes(x.payload))
def in_udp(data):
    frame = Ether(src="02:00:00:00:00:01", dst="02:00:00:00:00:02")/IP(src="10.0.0.1", dst="10.0.0.2")/UDP(sport=40000, dport=7700)/Raw(data)
    f = D + "/one.pcap"; wrpcap(f, [frame]); x = rdpcap(f)[0]
    if F.Msg in x:
        m = x[F.Msg]; return "no error; read as %s; count %s, total %s, records %s" % (layers(x), m.count, m.total, [(r.kind, r.len, bytes(r.data)) for r in m.recs])
    return "no error; read as %s" % layers(x)
def look(label, data):
    print("  " + label)
    for how, fn in (("handed to Msg(...)", direct), ("in a UDP datagram from a capture", in_udp)):
        for dbg in (0, 1):
            conf.debug_dissector = dbg
            try:
                print("     %-32s debug_dissector=%d -> %s" % (how, dbg, fn(data)))
            except Exception as ex:
                print("     %-32s debug_dissector=%d -> %s: %s" % (how, dbg, type(ex).__name__, str(ex)[:70]))
    conf.debug_dissector = 0

print("== E1: the message ends too early, inside a record or between fields")
look("3 bytes missing from the last record's data", good[:-3])
look("ends right after the second record's header", good[:14])
look("ends after 3 bytes: magic and count are there, total is not", good[:3])
print("== E2: the message ends in the middle of a header field (4 bytes: one of the two bytes of total)")
look("4 bytes", good[:4])
print("== E3: the count is wrong")
look("count says 5, three records are there", good[:2] + b"\x05" + good[3:])
look("count says 1, three records are there", good[:2] + b"\x01" + good[3:])
print("== E4: a record's length is wrong")
look("the second record's len says 200", good[:13] + b"\xc8" + good[14:])
print("== E4b: the well-formed message cut at ten random places: n = random.randint(0, len(message)) after random.seed(99)")
import random
random.seed(99)
for i in range(10):
    n = random.randint(0, len(good))
    try:
        m = F.Msg(good[:n]); print("  %2d bytes -> no error, count %s, records %s" % (n, m.count, [(r.kind, r.len, bytes(r.data)) for r in m.recs]))
    except Exception as ex:
        print("  %2d bytes -> %s: %s" % (n, type(ex).__name__, str(ex)[:60]))
print("== E5: a short message built again")
x = F.Msg(good[:-3]); again = bytes(x)
print("  dissected from the message with 3 bytes missing; bytes(...) of that object: %s" % again.hex())
print("  equal to the short input: %s; the last record still says len %d with %d bytes of data" % (again == good[:-3], x.recs[-1].len, len(x.recs[-1].data)))
y = x.copy(); y.recs[-1].data = b"gamma!"; print("  after putting the data back on a copy and building: %s (equal to the well-formed message: %s)" % (bytes(y).hex(), bytes(y) == good))
print("== E6: what the dissected object of the short message offers for a check")
print("  count field %d, records in the list %d; total field %d, bytes of the message %d; records with len != len(data): %s" % (
    x.count, len(x.recs), x.total, len(good[:-3]), [(r.kind, r.len, len(r.data)) for r in x.recs if r.len != len(r.data)]))
z = F.Msg(good[:14]); print("  for the message that ends after the second record's header: count field %d, records in the list %d" % (z.count, len(z.recs)))
