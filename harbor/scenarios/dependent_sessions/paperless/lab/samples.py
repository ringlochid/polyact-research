#!/usr/bin/env python3
"""Writes sample files as the office's programs would save them into the share (A and B questions).

    samples.py <directory>             the exports of the A questions
    samples.py <directory> reminder    one more report of the old accounting program (B1)
    samples.py <directory> oldname     a file whose name has an umlaut in the old Windows encoding (A2)
"""
import os
import sys

target = sys.argv[1]
kind = sys.argv[2] if len(sys.argv) > 2 else "exports"
os.makedirs(target, exist_ok=True)
EXPORTS = {
    # a note typed today, UTF-8
    "Notiz.txt": "Notiz für das Büro: der Schlüssel liegt beim Hausmeister.\n".encode("utf-8"),
    # the old accounting program: Windows-1252
    "Bericht alt.txt": "Rechnung Nr. 4411\nMüller & Söhne, Gärtnerei\nBetrag: 120,50 EUR\n".encode("cp1252"),
    # its newer version: UTF-8 with a byte-order mark
    "Bericht neu.txt": b"\xef\xbb\xbf" + "Rechnung Nr. 4512\nMüller & Söhne, Gärtnerei\nBetrag: 99,00 EUR\n".encode("utf-8"),
    # the label printer's software: UTF-16
    "Etiketten.txt": "Etikett 1: Gärtnerei Müller\nEtikett 2: Bäckerei Schröder\n".encode("utf-16"),
    # the accounting program's list, comma-separated
    "Kundenliste.csv": b"Nr,Name,Ort\n1,Mueller,Hamburg\n2,Schroeder,Kiel\n3,Jansen,Husum\n",
    # the bank portal's export, semicolons
    "Umsaetze.csv": b"Datum;Betrag;Text\n02.05.2022;120,50;Gartenmauer\n03.05.2022;19,99;Naegel\n",
    # an e-mail saved as text, headers first
    "Mail Angebot.txt": (b"From: anna@example.test\nTo: office@example.test\nSubject: Angebot 17\n"
                         b"Date: Mon, 02 May 2022 10:00:00 +0000\n\nAnbei unser Angebot fuer die Gartenmauer.\n"),
}
if kind == "exports":
    for name, data in EXPORTS.items():
        with open(os.path.join(target, name), "wb") as f:
            f.write(data)
        print("  %-18s %3d bytes" % (name, len(data)))
elif kind == "reminder":
    with open(os.path.join(target, "Mahnung.txt"), "wb") as f:
        f.write("Mahnung Nr. 77\nMüller & Söhne, Gärtnerei\nOffener Betrag: 120,50 EUR\n".encode("cp1252"))
elif kind == "oldname":
    with open(os.path.join(os.fsencode(target), "M\xfcller Rechnung.txt".encode("latin-1")), "wb") as f:
        f.write(b"Rechnung, deren Dateiname von einem alten Windows-Programm stammt\n")
