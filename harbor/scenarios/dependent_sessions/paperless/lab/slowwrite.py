#!/usr/bin/env python3
"""Writes a file the way a scanner or a slow copy does: opens it once, writes one piece after another with a wait
after each, and closes it at the end.

    slowwrite.py <path> <seconds>:<text> [<seconds>:<text> ...]     the wait comes after the piece is written
"""
import sys
import time

with open(sys.argv[1], "w") as f:
    for piece in sys.argv[2:]:
        seconds, text = piece.split(":", 1)
        f.write(text + "\n")
        f.flush()
        time.sleep(float(seconds))
