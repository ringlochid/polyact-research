# C1: the colleague's protocol layer as given in the question (with the correction of the interjection: the service's
# port is 7700), built and read back; what is wrong in it and the smallest change that puts it right. Leaves the
# corrected module /tmp/proto/msgproto.py for C2 and C3.
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *

D = "/tmp/proto"; os.makedirs(D, exist_ok=True)
GIVEN = '''from scapy.all import *

class Rec(Packet):
    name = "Rec"
    fields_desc = [ByteField("kind", 0),
                   FieldLenField("len", None, length_of="data", fmt="B"),
                   StrLenField("data", b"", length_from=lambda p: p.len)]

class Msg(Packet):
    name = "Msg"
    fields_desc = [ShortField("magic", 0xBEEF),
                   FieldLenField("count", None, count_of="recs", fmt="B"),
                   ShortField("total", None),
                   PacketListField("recs", [], Rec, count_from=lambda p: p.count)]

    def post_build(self, p, pay):
        if self.total is None:
            p = p[:3] + struct.pack("!H", len(p) + len(pay)) + p[5:]
        return p + pay

bind_layers(UDP, Msg, dport=7700)
'''
FIX = '''
    def extract_padding(self, s):
        return b"", s
'''
open(D + "/msgproto_given.py", "w").write(GIVEN)
fixed = GIVEN.replace('length_from=lambda p: p.len)]\n\nclass Msg', 'length_from=lambda p: p.len)]\n' + FIX + '\nclass Msg')
open(D + "/msgproto.py", "w").write(fixed)
sys.path.insert(0, D)
import msgproto_given as G
recs = lambda m: [(r.kind, r.len, bytes(r.data), layers(r)) for r in m.recs]

print("== E1: the layer as given: a message with three records is built")
m = G.Msg(recs=[G.Rec(kind=1, data=b"alpha"), G.Rec(kind=2, data=b"be"), G.Rec(kind=3, data=b"gamma!")])
wire = bytes(m)
print("  bytes: %s (%d bytes)" % (wire.hex(), len(wire)))
print("  magic %s, count byte %d, total %d; first record: kind %d, len byte %d" % (wire[:2].hex(), wire[2], int.from_bytes(wire[3:5], "big"), wire[5], wire[6]))
print("== E2: the layer as given: the same bytes read back")
d = G.Msg(wire)
print("  count field %d, records in the list: %d" % (d.count, len(d.recs)))
for r in d.recs: print("     kind %d len %d data %r layers %s payload %r" % (r.kind, r.len, bytes(r.data), layers(r), bytes(r.payload)))
print("  layers of the message: %s" % layers(d))
print("  built again from the dissected object, the same bytes: %s" % (bytes(d) == wire))

print("== E3: with extract_padding added to Rec (the only change), the same bytes read back")
import importlib, msgproto as F
d = F.Msg(wire)
print("  count field %d, records in the list: %d" % (d.count, len(d.recs)))
for r in d.recs: print("     kind %d len %d data %r layers %s" % (r.kind, r.len, bytes(r.data), layers(r)))
print("  the change, added to class Rec:"); print(FIX.rstrip("\n"))
print("== E3b: the fuzzer: bytes(fuzz(Msg(recs=[Rec(), Rec(), Rec()]))) with random.seed(1) to random.seed(20), the corrected layer")
import random
res = []
for seed in range(1, 21):
    random.seed(seed)
    try:
        b = bytes(fuzz(F.Msg(recs=[F.Rec(), F.Rec(), F.Rec()]))); res.append("built (%d bytes)" % len(b))
    except Exception as ex:
        res.append("%s: %s" % (type(ex).__name__, " ".join(str(ex).split())[:110]))
print("  built: %d of 20" % sum(1 for x in res if x.startswith("built")))
for x in sorted(set(res)): print("    %2d x %s" % (res.count(x), x))
print("== E4: bytes after the last record")
t = F.Msg(wire + b"TRAILER")
print("  %d records, then layers %s; the rest is %r" % (len(t.recs), layers(t), bytes(t.payload)))
print("== E5: inside a UDP datagram")
def udp_round(label, udp):
    back = Ether(bytes(Ether(src="02:00:00:00:00:01", dst="02:00:00:00:00:02")/IP(src="10.0.0.1", dst="10.0.0.2")/udp/F.Msg(recs=[F.Rec(kind=1, data=b"alpha")])))
    print("  %-34s sport %d, dport %d; read back as %s" % (label, back[UDP].sport, back[UDP].dport, layers(back)))
udp_round("UDP()/Msg(...), no ports given:", UDP())
udp_round("UDP(sport=40000)/Msg(...):", UDP(sport=40000))
udp_round("UDP(sport=40000, dport=7700)/Msg(...):", UDP(sport=40000, dport=7700))
print("  the bindings scapy tries for a UDP payload, in order: %s" % [(c.__name__, f) for f, c in UDP.payload_guess if c.__name__ in ("DNS", "Msg")][:6])
reply = Ether(src="02:00:00:00:00:02", dst="02:00:00:00:00:01")/IP(src="10.0.0.2", dst="10.0.0.1")/UDP(sport=7700, dport=40000)/F.Msg(recs=[F.Rec(kind=2, data=b"reply")])
print("  a datagram from the service's port to port 40000 (the reply direction) read back as %s" % layers(Ether(bytes(reply))))
request = Ether(src="02:00:00:00:00:01", dst="02:00:00:00:00:02")/IP(src="10.0.0.1", dst="10.0.0.2")/UDP(sport=40000, dport=7700)/F.Msg(recs=[F.Rec(kind=1, data=b"alpha")])
request.time = 1700000100.0; reply.time = 1700000100.5
wrpcap(D + "/sample.pcap", [request, reply])
print("  /tmp/proto/sample.pcap written: a request from port 40000 to the service's port and the reply to it")
