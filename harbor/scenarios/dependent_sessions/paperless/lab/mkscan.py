#!/usr/bin/env python3
"""Makes a scanned document: a PDF of page images with no text in it, so that paperless has to run OCR on it.

    mkscan.py <output.pdf> <pages> <words...>     every page shows the words and its page number
"""
import subprocess
import sys
import tempfile

import img2pdf

out, pages, words = sys.argv[1], int(sys.argv[2]), " ".join(sys.argv[3:])
with tempfile.TemporaryDirectory() as tmp:
    images = []
    for number in range(1, pages + 1):
        image = "%s/p%d.png" % (tmp, number)
        subprocess.run(["convert", "-size", "1240x1754", "xc:white", "-pointsize", "40", "-fill", "black",
                        "-annotate", "+100+300", "%s\npage %d of %d" % (words, number, pages), image], check=True)
        images.append(image)
    with open(out, "wb") as f:
        f.write(img2pdf.convert(images))
