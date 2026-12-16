# C3: bindings of the layer of C1 (/tmp/proto/msgproto.py) to UDP: the reply direction, a second class on the same
# port, and what they do to packets that are built and to packets that were dissected before.
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *

D = "/tmp/proto"
if not os.path.exists(D + "/msgproto.py") or not os.path.exists(D + "/sample.pcap"):
    print("(the layer and the sample capture of the first question of this chain are not there: run c1.py first)"); sys.exit(1)
sys.path.insert(0, D)
import msgproto as F
PORT = 7700
def read():
    return [layers(p) for p in rdpcap(D + "/sample.pcap")]
def built(udp=None):
    b = Ether(bytes(Ether(src="02:00:00:00:00:01", dst="02:00:00:00:00:02")/IP(src="10.0.0.1", dst="10.0.0.2")/(udp if udp is not None else UDP(sport=40000))/F.Msg(recs=[F.Rec(kind=1, data=b"alpha")])))
    return "sport %d, dport %d, read back as %s" % (b[UDP].sport, b[UDP].dport, layers(b))

print("== E1: the layer as the first question left it (bound to UDP by destination port only)")
before = rdpcap(D + "/sample.pcap")
print("  sample.pcap (a request to the service's port, the reply from it) reads as: %s" % read())
print("  the client's way of building a request, UDP(sport=40000)/Msg(...): %s" % built())
print("== E2: the reply direction is bound too: bind_layers(UDP, Msg, sport=%d)" % PORT)
bind_layers(UDP, F.Msg, sport=PORT)
print("  sample.pcap reads as: %s" % read())
print("  the client's way of building a request, UDP(sport=40000)/Msg(...): %s" % built())
print("  with no port given at all, UDP()/Msg(...): %s" % built(UDP()))
print("  the packets that were read before the new binding: %s" % [layers(p) for p in before])
print("  the same reply built again from its own bytes: %s" % layers(Ether(bytes(before[1]))))
print("== E2b: the client's keep-alive, UDP(sport=40000)/Msg(recs=[Rec(kind=1, data=b\"alpha\")]), with both bindings made")
ka = Ether(src="02:00:00:00:00:01", dst="02:00:00:00:00:02")/IP(src="10.0.0.1", dst="10.0.0.2")/UDP(sport=40000)/F.Msg(recs=[F.Rec(kind=1, data=b"alpha")])
kb = Ether(bytes(ka))
print("  its Msg bytes: %s; UDP ports: sport %d, dport %d" % (bytes(ka[F.Msg]).hex(), kb[UDP].sport, kb[UDP].dport))
print("  read back from its bytes: layers %s; summary: %s" % (layers(kb), kb.summary()))
if DNS in kb:
    print("  the DNS layer's fields: id=%s rd=%s qdcount=%s ancount=%s nscount=%s arcount=%s qd=%r" % (kb[DNS].id, kb[DNS].rd, kb[DNS].qdcount, kb[DNS].ancount, kb[DNS].nscount, kb[DNS].arcount, kb[DNS].qd))
wrpcap(D + "/keepalive.pcap", [ka])
import subprocess as _sp
print("  tcpdump -nr keepalive.pcap: %s" % _sp.run(["tcpdump", "-nr", D + "/keepalive.pcap"], capture_output=True, text=True).stdout.strip().split(" ", 1)[1])
print("== E3: the order of the two bindings the other way round (in a fresh interpreter)")
import subprocess
code = ("import sys, warnings; warnings.filterwarnings('ignore'); sys.path.insert(0, %r)\n"
        "from scapy.all import *\nimport msgproto as F\n"
        "split_layers(UDP, F.Msg, dport=%d)\nbind_layers(UDP, F.Msg, sport=%d)\nbind_layers(UDP, F.Msg, dport=%d)\n"
        "b = Ether(bytes(Ether()/IP(src='10.0.0.1', dst='10.0.0.2')/UDP()/F.Msg(recs=[F.Rec(kind=1, data=b'alpha')])))\n"
        "print('  sport first, then dport: UDP()/Msg(...) built without ports: sport %%d, dport %%d' %% (b[UDP].sport, b[UDP].dport))\n"
        "bind_layers(UDP, F.Msg, sport=%d, dport=%d)\n"
        "b = Ether(bytes(Ether()/IP(src='10.0.0.1', dst='10.0.0.2')/UDP()/F.Msg(recs=[F.Rec(kind=1, data=b'alpha')])))\n"
        "print('  then one binding with both ports: sport %%d, dport %%d' %% (b[UDP].sport, b[UDP].dport))\n") % (D, PORT, PORT, PORT, PORT, PORT)
print(subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd="/app").stdout.rstrip())
print("== E4: building with the destination port given")
print("  UDP(sport=40000, dport=%d)/Msg(...): %s" % (PORT, built(UDP(sport=40000, dport=PORT))))
print("== E5: another class bound to the same port afterwards")
class Other(Packet):
    name = "Other"
    fields_desc = [StrField("blob", b"")]
bind_layers(UDP, Other, dport=PORT)
print("  after bind_layers(UDP, Other, dport=%d): sample.pcap reads as %s" % (PORT, read()))
print("  UDP()/Other() built without ports: dport %d" % Ether(bytes(Ether()/IP(src="10.0.0.1", dst="10.0.0.2")/UDP()/Other(blob=b"x")))[UDP].dport)
split_layers(UDP, F.Msg, dport=PORT)
print("  after split_layers(UDP, Msg, dport=%d): sample.pcap reads as %s" % (PORT, read()))
