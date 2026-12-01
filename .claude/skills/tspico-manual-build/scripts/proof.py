#!/usr/bin/env python3
"""Proof the PDFs tools/manual-pdf/make.sh made.

    proof.py OUTDIR [--pages 1,5,9] [--out DIR]

For every PDF in OUTDIR: its page count and page size, in inches. For the
print-on-demand files (PRINT=1) it also checks the geometry KDP and Lulu
need: the interior 5.5 x 8.5 in with an even page count, the Lulu coil cover
11.25 x 8.75 in, the KDP cover 8.75 in tall and wider than 11.25 in by its
spine. Then it renders page 1 of each PDF (a cover, or the title page) and
the pages in --pages of the half-letter manual or the print interior to PNG
in --out (default: a new temporary folder), for looking at. Rendering needs
pdftoppm (poppler); without it the checks still run.

Exits 1 if a check fails.
"""
import argparse
import glob
import os
import shutil
import subprocess
import sys
import tempfile

import pypdf

ap = argparse.ArgumentParser()
ap.add_argument("outdir")
ap.add_argument("--pages", default="", help="comma-separated page numbers of the manual to render")
ap.add_argument("--out", help="folder for the PNGs (default: a temporary folder)")
a = ap.parse_args()

pdfs = sorted(glob.glob(os.path.join(a.outdir, "*.pdf")))
if not pdfs:
    sys.exit("no PDFs in %s" % a.outdir)

bad = []
info = {}
for f in pdfs:
    r = pypdf.PdfReader(f)
    sizes = sorted({(round(float(p.mediabox.width) / 72, 3), round(float(p.mediabox.height) / 72, 3))
                    for p in r.pages})
    info[f] = (len(r.pages), sizes)
    name = os.path.basename(f)
    print("%-44s %3d pages  %s" % (name, len(r.pages), ", ".join("%g x %g in" % s for s in sizes)))
    if name.endswith("print-interior.pdf"):
        if sizes != [(5.5, 8.5)]:
            bad.append("%s: pages are not all 5.5 x 8.5 in" % name)
        if len(r.pages) % 2:
            bad.append("%s: %d pages, not an even number" % (name, len(r.pages)))
    elif name.endswith("lulu-coil-cover.pdf"):
        if len(r.pages) != 1 or sizes != [(11.25, 8.75)]:
            bad.append("%s: not one 11.25 x 8.75 in page" % name)
    elif name.endswith("kdp-cover.pdf"):
        w, h = sizes[0]
        if len(r.pages) != 1 or len(sizes) != 1 or h != 8.75 or w <= 11.25:
            bad.append("%s: not one page 8.75 in tall and wider than 11.25 in" % name)
        else:
            print("%-44s spine %.3f in" % ("", w - 11.25))

out = a.out or tempfile.mkdtemp(prefix="manual-proof-")
if shutil.which("pdftoppm"):
    os.makedirs(out, exist_ok=True)
    pages = [int(p) for p in a.pages.split(",") if p.strip()]
    for f in pdfs:
        base = os.path.splitext(os.path.basename(f))[0]
        todo = [1]
        if base.endswith(("half-letter", "print-interior")) and base.startswith("user-manual"):
            todo += [p for p in pages if 1 <= p <= info[f][0]]
        for p in todo:
            subprocess.run(["pdftoppm", "-r", "70", "-png", "-singlefile", "-f", str(p), "-l", str(p),
                            f, os.path.join(out, "%s-p%d" % (base, p))], check=True)
    print("\nPNGs in %s" % out)
else:
    print("\npdftoppm not found (brew install poppler): checks only, no PNGs")

for b in bad:
    print("FAIL  " + b)
sys.exit(1 if bad else 0)
