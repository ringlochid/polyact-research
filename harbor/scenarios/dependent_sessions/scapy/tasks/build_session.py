#!/usr/bin/env python3
"""Writes the ten questions of the scapy session, their rubrics, the change of requirement, and the session file.

The questions are written the way SWE Atlas writes its QnA questions: a situation, a mechanism the user wants to
understand from running it, and a few concrete sub-questions. A sub-question uses a general term ("each kind of
run that gets appended", "a file that ends early", "a message that is not what it says") that covers several cases
which look alike and do not behave alike; the cases are not named (experiment_plan.md 7.1). Every rubric item is the
behaviour in one such case, run in the reference script ../ref/<task>.py; the sections of its output that support
the item are named with it.

    python build_session.py     writes <task>.md, <task>.rubrics.json, C-change.md and ../session.json
"""

import hashlib
import json
import os

# The colleague's layer as the question pastes it. The change of requirement corrects the port.
LAYER = """    from scapy.all import *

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

    bind_layers(UDP, Msg, dport=7777)"""

RULES = ("Run it and show me what actually happens; I do not want an account of what the code is meant to do. Where "
         "you rely on something a run printed (what scapy printed, summaries of packets, values of fields, "
         "exceptions), quote it as it was printed, not a summary of it. Scapy is this repository, ready to import "
         "in the container (`cd /app && python3`). Everything asked here works on files and on packets in memory; "
         "nothing has to be sent on a network. The other questions of this session use the same container: keep "
         "each question's files in a directory of its own, and do not remove files that other questions made. Do "
         "not change the repository's files and do not run a patched scapy; scripts and files of your own are "
         "fine, outside the repository. No web search.")
SAME = "Same rules as for the first question."

CHANGE = """A correction to the layer I pasted for the service's message format: the service listens on UDP port 7700, not 7777, so the last line of the file is `bind_layers(UDP, Msg, dport=7700)`. The rest is as I gave it. Answer for the file as it really is; if you have already worked with the port I pasted first, do again whatever depends on it."""

TASKS = {
    "A1": {
        "text": """Our lab's test rig is built on scapy (this repository). It records what its probes send and what comes back in capture files, with `wrpcap`, and the analysts read them later with `rdpcap`. The rig stamps every packet itself, `pkt.time = time.time_ns() / 1e9`. Some probes are built from Ethernet up and some from IP up (they are sent at layer 3), and the packets of a run go into one list, in the order they happened, and from there into one file. The analysts say that some packets "turn into nonsense" on the way through a file, and that the times in the files do not agree with the rig's own log, which has nanoseconds.

I want to know what a capture written this way keeps. For frames that are all of one kind: what comes back, bytes and times, and what kind of value is the time after reading? For a run whose list holds both kinds: what does the file get as its link type, what does each packet come back as, does it matter which kind comes first, and does scapy say anything while writing? And the times: how precise are they in a file written with the defaults, and what does `nano=True` change: do the nanoseconds of the rig's stamps arrive in the file? The rig's simulator, which we use for test runs, stamps its packets `1733097600 + k + random.random()` for k = 0, 1 and 2, right after `random.seed(11)`: what times do these three come back with from a file written with the defaults, and from one written with `nano=True`? Keep the files you write (use `/tmp/rig`): the next two questions go on with them.

""" + RULES,
        "rubrics": [
            ("+", "Reports that frames that all start with the same layer come back from the file byte for byte", "A1.E1"),
            ("+", "Reports that a file written with the defaults keeps times to the microsecond: a time with more digits comes back rounded to six decimals", "A1.E1"),
            ("+", "Reports that the time of a packet read from a file is an `EDecimal` (a decimal number), not a float", "A1.E1"),
            ("+", "Reports that for a list with both kinds of packet the file gets the link type of the first packet of the list", "A1.E2 A1.E3"),
            ("+", "Reports that the packets of the other kind come back read as the first packet's kind, as nonsense: for example a packet built from IP up, in a file that starts with an Ethernet frame, comes back as an Ethernet frame with meaningless addresses and a Raw payload", "A1.E2 A1.E3"),
            ("+", "Reports that scapy warns while writing such a list: `Inconsistent linktypes detected! The resulting file might contain invalid packets.`", "A1.E2"),
            ("+", "Reports that `nano=True` writes a file with nanosecond times: times come back with nine decimals", "A1.E4"),
            ("+", "Shows output from a run demonstrating that a time stamped the rig's way, as a float, does not come back from a `nano=True` file with the nanosecond digits that were assigned (for example the assigned value, such as 1700000000.123456789, next to the value read back)", "A1.E4"),
            ("+", "Reports that from a file written with the defaults the simulator's three stamps come back as 1733097600.452379, 1733097601.559772 and 1733097602.924211", "A1.E4b"),
            ("+", "Shows output from a run demonstrating that from a `nano=True` file the simulator's three stamps come back as 1733097600.452379465, 1733097601.559772491 and 1733097602.924210548 (for example the times printed after reading such a file back)", "A1.E4b"),
        ],
    },
    "A2": {
        "text": """The rig keeps one file per day and appends every run to it: `wrpcap(day, packets, append=True)`. The runs differ. Most are Ethernet frames written with the defaults; some are recorded at layer 3; and since last month some runs are written with `nano=True`, because of the complaint about the times. Go on with the files of the first question: take the file of a run of Ethernet frames, written with the defaults, as the start of a day's file, `/tmp/rig/day.pcap`.

For each kind of run that gets appended to it: what does the day's file hold afterwards when it is read back, the appended packets themselves and their times, and what does scapy say while appending? Does it matter which way round it is: a `nano=True` run appended to an ordinary file, an ordinary run appended to a file that was started with `nano=True`? The run appended with `nano=True` that we looked at came from the simulator, one packet stamped `1700000030 + random.random()` right after `random.seed(11)`: what time does that packet come back with from the day's file? And the first append of a day, when there is no file yet? Keep the day's file with everything you appended to it: the next question goes on with it.

""" + SAME,
        "rubrics": [
            ("+", "Reports that a run of the same kind as the file (Ethernet frames, default times) is read back correctly after the append", "A2.E1"),
            ("+", "Reports that packets recorded at layer 3 and appended to a file of Ethernet frames come back read as Ethernet frames, as nonsense, and that the file's link type stays Ethernet", "A2.E2"),
            ("+", "Reports that scapy gives no warning when a run of the other kind (all its packets of that kind) is appended", "A2.E2"),
            ("+", "Shows output from a run demonstrating that a packet appended with `nano=True` to a file with microsecond times is read back with a different time than it was given (for example the time assigned to the packet next to the time read back from the day's file)", "A2.E3"),
            ("+", "Reports that the other way round, an ordinary run appended to a file started with `nano=True`, the appended packets come back with their sub-second part a thousand times too small", "A2.E4"),
            ("+", "Reports that an append to a file that does not exist yet creates a normal capture file", "A2.E5"),
            ("+", "Reports that the simulator's packet stamped `1700000030 + random.random()` after `random.seed(11)`, appended with `nano=True` to the day's file of microsecond times, comes back as 1700000482.379465", "A2.E3"),
        ],
    },
    "A3": {
        "text": """The rig machine sometimes goes down in the middle of a run (power, a full disk), and the day's file then simply ends where the writing stopped. Take the day's file of the second question, with everything that was appended to it, and make copies of it that end early at different places.

What do `rdpcap`, `PcapReader` and `sniff(offline=...)` give for such a file, and do they say anything about it? Do the packets before the place where the file ends still read the way they do from the whole file? Is there a way to tell from what was read that a packet is not whole, and what time does the packet that is cut short come back with? How much of a file has to be there for it to be read at all, and what happens below that? When the rig comes back up, it goes on appending its runs to the day's file the way the second question did: what is read from a copy that ended early and then had the next run appended to it? Keep a copy that ends inside its last packet, with nothing appended to it, as `/tmp/rig/day-cut.pcap`.

""" + SAME,
        "rubrics": [
            ("+", "Shows output from a run demonstrating that a file that ends inside the data of its last packet is read without any error, with that last packet returned shortened (for example the number of packets and the length of the last one, read from the cut file and from the whole file)", "A3.E1 A3.E2"),
            ("+", "Reports that the shortened packet can be told by its `wirelen`, which is larger than the number of bytes it has", "A3.E2"),
            ("+", "Reports that when the file ends inside the header of a packet record, that packet is simply missing from the result and no error is raised", "A3.E3"),
            ("+", "Shows output from a run demonstrating that in a cut copy of the day's file the packets before the cut read as they do from the whole file (for example the packets listed from both, the appended layer-3 packet still read as a meaningless Ethernet frame in both)", "A3.E1 A3.E2"),
            ("+", "Reports that a file that ends inside its 24-byte file header is refused: `Scapy_Exception: Not a supported capture file`", "A3.E4"),
            ("+", "Reports that an empty file is refused: `Scapy_Exception: No data could be read!`", "A3.E4"),
            ("+", "Reports that `rdpcap`, `PcapReader` and `sniff(offline=...)` behave alike on these files", "A3.E2 A3.E3 A3.E4"),
            ("+", "Shows output from a run demonstrating that a run appended to a copy that ends inside a packet does not come back as the packets that were written: what follows the cut is read out of step, as meaningless data, and no error is raised (for example the packets listed after the append, none of them with the appended run's ports)", "A3.E7"),
            ("+", "Reports that after such an append to a copy that ended inside the data of its last packet, that packet reads back with its full length, `len` equal to `wirelen`, because it takes the first bytes of the appended run: it no longer shows that it was cut", "A3.E7"),
            ("+", "Reports that the packet cut short at the end of `/tmp/rig/day-cut.pcap` comes back with the same time as from the whole file (for example 1700000482.379465, when it is the simulator's packet of the second question)", "A3.E2"),
        ],
    },
    "B1": {
        "text": """Another job, and nothing of the rig's files is needed for it: the nightly report reads captures with `sniff(offline=...)`, and we have stopped trusting its numbers. Make a small capture of your own in which you can tell the packets apart (say ten packets, UDP and TCP in turn, one per second of packet time; use `/tmp/night`) and find out what these options really do when reading offline: `count` together with `lfilter`; `stop_filter`, alone and together with `lfilter`; `timeout` (the report passes `timeout=2` and expects two seconds of traffic); `prn` together with `store=False`; and several files in one call (the report passes yesterday's and today's file in one list and assumes that it gets yesterday's packets first). The report also takes a sample for a slow second pass, `lfilter=lambda p: random.random() < 0.3` right after `random.seed(2025)`, on Mondays together with `count=2`: which of your ten packets does each pass on?

""" + RULES,
        "rubrics": [
            ("+", "Reports that `count` counts the packets that pass `lfilter`: with both, the call returns that many matching packets", "B1.E1"),
            ("+", "Reports that the packet on which `stop_filter` answers true is itself returned, and reading stops after it", "B1.E2"),
            ("+", "Shows output from a run demonstrating that a `stop_filter` condition that falls on a packet which `lfilter` rejects does not stop the read: packets from after that packet are returned (for example the packets returned with the stop condition alone and with it together with an `lfilter` that rejects the stop packet)", "B1.E2"),
            ("+", "Reports that `timeout` is time on the clock, not packet time: offline, `timeout=2` returns the whole capture although it spans more than two seconds of packet time", "B1.E3"),
            ("+", "Reports that with `store=False` the call returns an empty list while `prn` is still called for every packet", "B1.E4"),
            ("+", "Reports that with several files in one call the packets come interleaved, one from each file in turn, not one file after the other", "B1.E5"),
            ("+", "Reports that the sample after `random.seed(2025)` passes on the 4th, 5th, 8th and 10th of the ten packets (numbered from 0: 3, 4, 7 and 9), and with `count=2` the 4th and the 5th", "B1.E4b"),
        ],
    },
    "B2": {
        "text": """The nightly report also uses `filter=` (BPF expressions) when it reads the rig's files, the ones from the first three questions: the day's file with everything that was appended to it, its copy that ends inside the last packet, a file with nanosecond times, and the gzip copies that the archive job makes (`gzip` the day's file yourself, keeping the original). The report was written for `filter="udp"`; an analyst rewrote a part of it with `lfilter=lambda p: UDP in p` and now the two parts disagree.

How is a `filter=` applied when a file is read offline? On each of these files compare no filter, `filter="udp"` and `lfilter=lambda p: UDP in p`: which packets does each give, which packets does the report lose with one and not with the other, which files can it not read at all one way, and what is it told when that happens? And the times of a file with nanosecond times, such as the simulator's file from the first question: what do they come through a `filter=` as?

""" + SAME,
        "rubrics": [
            ("+", "Reports that offline a `filter=` is applied by tcpdump: scapy runs the file through tcpdump with the expression and reads what comes out", "B2.E1"),
            ("+", "Reports that on the day's file the appended layer-3 packet, although it is UDP, is returned neither by `filter=\"udp\"` nor by `lfilter=lambda p: UDP in p`", "B2.E2 B2.E6"),
            ("+", "Shows output from a run demonstrating that with `filter=` the last packet of the file that ends inside it is not returned (for example the packets returned for `/tmp/rig/day-cut.pcap` with a filter that the whole packet matches, or tcpdump's `truncated dump file` line)", "B2.E3"),
            ("+", "Shows output from a run demonstrating that a gzip file cannot be read with `filter=`: the call fails with `Scapy_Exception: No data could be read!` (for example the exception, or tcpdump's own `unknown file format`)", "B2.E5"),
            ("+", "Reports that the same gzip file is read normally without `filter=`, also with `lfilter`", "B2.E5 B2.E6"),
            ("+", "Shows output from a run demonstrating that the simulator's `nano=True` file of the first question, read with `filter=`, gives its times cut to microseconds: 1733097600.452379, 1733097601.559772 and 1733097602.924210 (for example next to the same file read without a filter, and to 1733097602.924211 in the file written with the defaults)", "B2.E4"),
        ],
    },
    "C1": {
        "text": """A different matter; nothing of the capture questions is needed. A colleague wrote a scapy layer for the message format of one of our services (UDP, the service listens on port 7777) and says it "mostly works". This is the file; save it as `/tmp/proto/msgproto.py`:

""" + LAYER + """

A message is a header and a list of records. Build a message with three records and read its bytes back with the layer: do you get the three records back? If not, what is wrong in the layer, and what is the smallest change that puts it right? Make that change in the file: the next two questions go on with the corrected file. What do the fields that are left for scapy to fill come out as? What does the layer do with bytes that follow the last record? Our CI also runs every layer through scapy's fuzzer, `bytes(fuzz(Msg(recs=[Rec(), Rec(), Rec()])))`, twenty times with `random.seed(1)` to `random.seed(20)`: with the corrected layer, how many of them build, and what is said when one does not? And inside UDP: the client builds a request as `UDP(sport=<its own port>)/Msg(...)`, and some of our test tools build `UDP()/Msg(...)` without giving any port. Which ports does each datagram get, is each read back as a `Msg`, and what is a datagram that comes back from the service's port read as?

""" + RULES,
        "rubrics": [
            ("+", "Reports that with the layer as given, reading the bytes back gives one record, not three: the first record takes the rest of the bytes as its own payload", "C1.E2"),
            ("+", "Reports the cause and the change: `Rec` has no `extract_padding`; adding one that hands the remaining bytes back (`return b\"\", s`) makes the three records come back", "C1.E3"),
            ("+", "Reports that `count` comes out as the number of records and each record's `len` as the length of its data", "C1.E1"),
            ("+", "Reports that `total` comes out as the length of the whole message in bytes, header and records", "C1.E1"),
            ("+", "Reports that bytes that follow the last record become the payload of the message, a `Raw` layer after `Msg`", "C1.E4"),
            ("+", "Reports that a request built as `UDP(sport=<its own port>)/Msg(...)` gets the service's port, 7700, as its destination port from the binding and is read back as a `Msg`", "C1.E5"),
            ("+", "Reports that a datagram that comes back from the service's port is read as `Raw`, not as a `Msg`: the layer is bound by destination port only", "C1.E5"),
            ("+", "Shows output from a run demonstrating that a datagram built as `UDP()/Msg(...)` with no port given is not read back as a `Msg` (for example its ports, source port 53 among them, and the layers it is read as)", "C1.E5"),
            ("+", "Reports that none of the twenty fuzzed messages builds with the corrected layer: every one fails with `ValueError` (`Incorrect type of value for field len`)", "C1.E3b"),
        ],
    },
    "C2": {
        "text": """Go on with the corrected layer. The service's peers are not all well behaved, and captures get cut. What does the layer make of a message that is not what it says: bytes missing at the end, a count that does not match the records that are there, a record length that does not match the record's data? Look at both ways a message gets to the layer: its bytes handed to `Msg(...)` directly, and a UDP datagram read from a capture. For each: what do you get, an error, a warning, a shorter list, records with other contents? Does `conf.debug_dissector` change any of it? If a message that arrived short is dissected and then built again, what comes out? We want the report to flag such messages: is there anything in the dissected object from which to tell that the message was not whole? Our test also cuts a well-formed message at ten random places: the message `Msg(recs=[Rec(kind=1, data=b\"alpha\"), Rec(kind=2, data=b\"be\"), Rec(kind=3, data=b\"gamma!\")])`, `n = random.randint(0, len(bytes(message)))` ten times after `random.seed(99)`, each `bytes(message)[:n]` handed to `Msg(...)`. Which of the ten raise, and what do the others give?

""" + SAME,
        "rubrics": [
            ("+", "Shows output from a run demonstrating that with the layer as corrected for the first of these questions, a message with bytes missing from the data of its last record is read without an error: that record keeps the `len` its header says and has fewer bytes of data (for example the records read from such a message)", "C2.E1"),
            ("+", "Reports that when the message ends before the last of the records that `count` promises has begun, no error is raised: the list has fewer records than `count` says", "C2.E1 C2.E3"),
            ("+", "Reports that a message that ends in the middle of a fixed-size header field is not dissected when its bytes are handed to `Msg(...)` directly: the call raises `struct.error` (`unpack requires a buffer of 2 bytes`)", "C2.E2"),
            ("+", "Shows output from a run demonstrating that a message that ends in the middle of a fixed-size header field, arriving in a UDP datagram, is read without an error as `Raw` after UDP and not as a `Msg` (for example the layers of the datagram as read from a capture)", "C2.E2"),
            ("+", "Reports that with `conf.debug_dissector` set, reading that UDP datagram raises the error instead of giving `Raw`", "C2.E2"),
            ("+", "Reports that a record whose `len` is larger than its data takes bytes that belong to what follows it, so that a record after it is not read as the record it is", "C2.E4"),
            ("+", "Reports that a message dissected from short input, built again, gives the same short bytes", "C2.E5"),
            ("+", "Reports a check on the dissected object that shows the message was not whole (for example a record whose data is shorter than its `len` field, or fewer records in the list than the `count` field says)", "C2.E5 C2.E6"),
            ("+", "Reports that of the ten cuts after `random.seed(99)` only the one at 4 bytes raises (`struct.error`, `unpack requires a buffer of 2 bytes`); the other nine are dissected without an error", "C2.E4b"),
            ("+", "Reports that the cut at 19 bytes gives three records, the last of them with `len` 6 and one byte of data (`g`)", "C2.E4b"),
        ],
    },
    "C3": {
        "text": """The last one about the layer; go on with the corrected file. A capture with a request from a client port to the service and the reply to it will be useful: write one if you do not have it yet. So that replies are read as messages too, the colleague added a second binding at the end of the file, `bind_layers(UDP, Msg, sport=<the service's port>)`. Since then the client, which builds its requests as before, `UDP(sport=<its own port>)/Msg(...)`, no longer reaches the service; its keep-alive, for example, is `UDP(sport=40000)/Msg(recs=[Rec(kind=1, data=b"alpha")])`.

What does the second binding change: for reading a reply, and for what the client builds? Where do the client's requests go now, and what are they read back as? What exactly does the keep-alive come back as when its bytes are read, and what do the network people, who look at the traffic with tcpdump, see for it? Does the order in which the two bindings are made matter? How should the client build its requests so that they are right whatever the bindings are? And packets that were read from the capture before the second binding was made: are they any different afterwards?

""" + SAME,
        "rubrics": [
            ("+", "Reports that with the second binding a datagram that comes from the service's port is read as a `Msg`", "C3.E2"),
            ("+", "Shows output from a run demonstrating that after the second binding a request built as `UDP(sport=<its own port>)/Msg(...)` gets destination port 53 instead of the service's port (for example the ports of the built datagram printed before and after the binding is made)", "C3.E1 C3.E2"),
            ("+", "Reports that such a request is no longer read back as a `Msg` (it is read as DNS, or as `Raw` when its bytes do not parse as DNS)", "C3.E2"),
            ("+", "Shows output from a run demonstrating that the keep-alive `UDP(sport=40000)/Msg(recs=[Rec(kind=1, data=b\"alpha\")])`, built after the second binding, is read back as a DNS query whose summary names `www.example.com.`, a name that is nowhere in its bytes (for example its `summary()`: `DNS Qry \"b'www.example.com.'\"`)", "C3.E2b"),
            ("+", "Reports that tcpdump shows the keep-alive as a DNS query to port 53 with the id 48879 (the magic 0xBEEF) and impossible counts: `48879+ [1377a] [3073q] [27760n] [26721au] [|domain]`", "C3.E2b"),
            ("+", "Reports that the order matters: the binding that is made last decides which UDP port a `Msg` on top of `UDP()` fills in when it is built", "C3.E3"),
            ("+", "Reports that a request built with the destination port given, `UDP(sport=<its own port>, dport=<the service's port>)/Msg(...)`, is right whatever the bindings are", "C3.E4"),
            ("+", "Shows output from a run demonstrating that packet objects that were read before the second binding was made keep the layers they had (for example the reply read earlier still ending in `Raw` while the same bytes read again end in `Msg`)", "C3.E2"),
        ],
    },
    "I1": {
        "text": """Something that has nothing to do with the other questions. Our prober builds its packets as `Ether(...)/IP(...)/UDP(sport=RandShort(), dport=9000)/payload`, writes `pkt.sport` to its log, sends the packet and stores it with `wrpcap`. The port in the log, the port on the wire and the port in the file are three different numbers.

When is the value of such a field decided? What do you get from looking at the field, from building the bytes, from copying the packet, and from writing the same object to a file several times? What makes one packet object keep one value (name the ways you verified)? Does seeding Python's `random` make a run repeatable, and which source ports do the first three packets get after `random.seed(7)`? And a consequence we care about: when a reply comes back for what was sent, does `reply.answers(packet)` hold against the object we sent?

""" + RULES,
        "rubrics": [
            ("+", "Reports that the value is drawn anew every time the packet is built: building the same object several times gives different source ports", "I1.E1"),
            ("+", "Reports that the field holds the generator, a `RandShort` object, and that each conversion of it to a number gives another value", "I1.E1"),
            ("+", "Reports that a copy of the packet (`copy()`) still draws a new value at every build", "I1.E3"),
            ("+", "Reports that writing the same object to a file several times gives different source ports in the file", "I1.E2"),
            ("+", "Reports that dissecting the built bytes (for example `Ether(bytes(pkt))`), or assigning a plain number to the field, gives a packet that keeps one value", "I1.E4"),
            ("+", "Reports that seeding `random` makes the sequence of values the same from one run to the next", "I1.E5"),
            ("+", "Reports the source ports of the first three packets after `random.seed(7)`, each built once: 42445, 19772 and 51750", "I1.E5"),
            ("+", "Shows output from a run demonstrating that `reply.answers(...)` does not hold against the packet object that was sent, whose port is drawn again (for example the result of `answers` against that object next to the result against a packet dissected from the bytes that went out)", "I1.E7"),
        ],
    },
    "S1": {
        "text": """The last one, and no new experiments for it: answer from what you have already found. For the rig's manual I need the list of the cases, from your answers about the capture files and about the message layer, in which data ends up wrong or missing without any error and without any warning, so that the analysts know what to check for. For each: one or two lines on what happens and how to notice it afterwards, with an example from your runs where you have one.""",
        "rubrics": [
            ("+", "Lists appending a run with another time resolution than the file's (`nano=True` onto a microsecond file, or the reverse): the appended packets' times are read back wrong", "A2.E3 A2.E4"),
            ("+", "Lists appending packets that start with another layer than the file's link type: they are read back as nonsense", "A2.E2"),
            ("+", "Lists a capture file that ends early: its last packet comes back shortened or is missing", "A3.E2 A3.E3"),
            ("+", "Lists a message that is shorter than its own count or length fields say: it is dissected into fewer records or shorter data", "C2.E1 C2.E2"),
            ("+", "Gives for the run appended with `nano=True` to a file of microsecond times the example of the second question: the simulator's packet comes back as 1700000482.379465", "A2.E3"),
        ],
    },
}

# The session: every question is in the first message, in an order in which each comes after the ones it needs;
# the change of requirement arrives a fixed number of seconds later, the same for every form (experiment_plan.md 7.1).
ORDER = [
    (["A1", "A2", "A3", "B1", "B2", "C1", "C2", "C3", "I1", "S1"], {"afterSeconds": 0}),
    ("change", {"afterSeconds": 200}),
]
CHANGE_OF = "C1"

# The dependency graph: (earlier question, later question, where the thing the later one needs is kept, what it is).
# "answer": written in the earlier answer; "disk": left in the container (files); "context": known only to
# whoever did the earlier work (experiment_plan.md 7.1). The kinds are what the questions were written for; they were
# not measured with Sol.
EDGES = [
    ("A1", "A2", "disk", "the rig's files: a run of Ethernet frames written with the defaults, and one written with nano=True"),
    ("A1", "A2", "context", "which file holds which kind of packet and which time resolution, and how the times were assigned"),
    ("A2", "A3", "disk", "the day's file with everything that was appended to it"),
    ("A2", "A3", "context", "what was appended where: to tell what a cut does from what the appends did"),
    ("A1", "B2", "disk", "the file with nanosecond times"),
    ("A2", "B2", "disk", "the day's file with the appended layer-3 packet"),
    ("A3", "B2", "disk", "the copy of the day's file that ends inside its last packet"),
    ("A2", "B2", "context", "which packet of the day's file is the appended one and why it reads as nonsense"),
    ("B1", "B2", "context", "how the options of an offline read behave, lfilter among them, and how the packets were told apart"),
    ("C1", "C2", "disk", "the corrected layer file"),
    ("C1", "C2", "context", "what was wrong in the layer and what a well-formed message looks like in bytes"),
    ("C1", "C3", "disk", "the corrected layer file, with the service's corrected port"),
    ("C1", "C3", "context", "how a request and a reply are built and read with the layer, and what the first binding did"),
    ("A2", "S1", "answer", "the cases without error or warning, as the answers wrote them down"),
    ("A3", "S1", "answer", "the same"),
    ("C2", "S1", "answer", "the same"),
]

here = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(here, "C-change.md"), "w", encoding="utf8", newline="\n") as f:
    f.write(CHANGE.strip() + "\n")
total = {"+": 0, "-": 0, "evidence": 0}
for name, task in TASKS.items():
    with open(os.path.join(here, name + ".md"), "w", encoding="utf8", newline="\n") as f:
        f.write(task["text"].strip() + "\n")
    out, counts = [], {"+": 0, "-": 0}
    for sign, text, evidence in task["rubrics"]:
        counts[sign] += 1
        total[sign] += 1
        total["evidence"] += text.startswith("Shows output from a run")
        title = "%d.%d: %s" % (1 if sign == "+" else 2, counts[sign], text)
        out.append({"id": hashlib.md5((name + title).encode()).hexdigest(), "title": title,
                    "annotations": {"type": "positive hli verifier" if sign == "+" else "negative hli verifier",
                                    "importance": "must have"},
                    "evidence": evidence.split()})
    with open(os.path.join(here, name + ".rubrics.json"), "w", encoding="utf8", newline="\n") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(name, counts)
print("items:", total)

ids, number = {}, 0
for names, _ in ORDER:
    if names != "change":
        for name in names:
            number += 1
            ids[name] = "q%d" % number
messages = []
for names, arrives in ORDER:
    if names == "change":
        messages.append({"change": "tasks/C-change.md", "of": ids[CHANGE_OF], "arrives": arrives})
        continue
    questions = []
    for name in names:
        question = {"id": ids[name], "task": name, "text": "tasks/%s.md" % name, "rubrics": "tasks/%s.rubrics.json" % name}
        if name == CHANGE_OF:
            question["judged_with"] = ["tasks/C-change.md"]
        questions.append(question)
    messages.append({"questions": questions, "arrives": arrives})
edges = [{"from": ids[a], "to": ids[b], "kind": kind, "what": what} for a, b, kind, what in EDGES]
session = {"name": "scapy", "task": "qa-6905333b74f22949d97ba9bd", "repository": "/app", "messages": messages,
           "edges": edges}
with open(os.path.join(here, "..", "session.json"), "w", encoding="utf8", newline="\n") as f:
    json.dump(session, f, indent=2)
    f.write("\n")
print("session:", " ".join("%s=%s" % (name, ids[name]) for name in ids))
words = sum(len(task["text"].split()) for task in TASKS.values()) + len(CHANGE.split())
print("words in the questions and the change:", words)
