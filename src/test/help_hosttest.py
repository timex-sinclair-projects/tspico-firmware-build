#!/usr/bin/env python3
"""The tpi:help files on the SD card ("SD card/help/*.txt") keep up with the
firmware.

Checks:
  - every tpi: command in the dispatch table (TS2068_IO's SA_funct) has a
    help file, <command>.txt, except the ones sent by the ROM rather than
    typed (INTERNAL below), the reserved words (mapped to SA_NOT_IMP) and
    the ones with no user documentation yet (UNDOCUMENTED); an entry in
    either list that no longer needs to be there fails too, so the lists
    stay short;
  - every config.ini key LOAD_CONFIG knows (its default_values) is in
    help/config.txt and in the user manual's Appendix D.1;
  - every help file is printable ASCII (no tabs: GETHELP turns anything
    else into "?"), and a line longer than the 2068's 32 columns breaks
    between words at each 32nd column, where the screen wraps it;
  - every "See also:" name, and every topic the built-in summary
    (GETHELP with no argument) names, has a help file.

Run:  python3 src/test/help_hosttest.py
"""

import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", ".."))
TSPICO = os.path.join(REPO, "src", "TS", "tspico.py")
HELP = os.path.join(REPO, "SD card", "help")
MANUAL = os.path.join(REPO, "docs", "manual", "user-manual.md")
WIDTH = 32

# Sent by the ROM (the f: and d: files, the streams, the r: RAM disk) or by
# the ROM loaders, never typed: the manual says so in 10.4.
INTERNAL = {
    "fopen", "chopen", "chwr", "chrd", "chclose", "chcat",
    "ropen", "rblk", "rmask", "rchopen", "rchgrow", "rchclose",
}
# Real commands with no user documentation yet: the Megabank board's
# RAM disk is not in the manual.
UNDOCUMENTED = {"ram"}

FAILS = []


def check(name, ok, detail=""):
    print(("  PASS  " if ok else "  FAIL  ") + name + ("" if ok else ": " + detail))
    if not ok:
        FAILS.append(name)


def read(path):
    with open(path, encoding="latin-1", newline="") as f:
        return f.read()


SRC = read(TSPICO)
TOPICS = {f[:-4].lower(): f for f in os.listdir(HELP) if f.endswith(".txt")}


def dispatch():
    """{command: handler} from the SA_funct literal in TS2068_IO."""
    start = SRC.index("SA_funct = {")
    end = SRC.index("}", start)
    return {k.lower(): v for k, v in
            re.findall(r'"TPI:([A-Z0-9_]+)"\s*:\s*([A-Za-z_][\w.]*)', SRC[start:end])}


def config_keys():
    return re.findall(r'default_values\["([A-Z0-9_]+)"\]\s*=', SRC)


def appendix_d1():
    text = read(MANUAL)
    start = text.index("\n## D.1 ")
    end = text.index("\n## ", start + 1)
    return text[start:end]


def summary_names():
    """The topics GETHELP's summary points to: the "Topics for More" list
    and its "See also" lines."""
    start = SRC.index("Topics for More")
    end = SRC.index("if EXT_SA_FUNCT:", start)
    lines = re.findall(r"M\.append\('(.*)'\)", SRC[start:end])
    names = []
    for line in lines:
        if line.startswith("See also:"):
            line = line[len("See also:"):]
        elif "- " in line:
            line = ",".join(re.findall(r"-\s+(\S+)", line))
        elif not (names and line and line[0].isalpha()):
            continue
        names += [n.strip() for n in line.split(",")]
    return [n for n in names if n]


def see_also(text):
    """The names in a file's "See also:" paragraph."""
    names = []
    for m in re.finditer(r"See also:(.*?)(?:\r?\n\s*\r?\n|\Z)", text, re.S):
        names += [n.strip().rstrip(".") for n in re.split(r"[,\r\n]", m.group(1))]
    return [n for n in names if n]


def bad_breaks(line):
    """The 32nd columns where the screen's wrap would split a word."""
    cols = []
    for k in range(WIDTH, len(line), WIDTH):
        if line[k - 1] not in " ,;:" and line[k] != " ":
            cols.append(k)
    return cols


print("tpi: commands have help files")
table = dispatch()
check("the dispatch table was found", len(table) > 40, "%d commands" % len(table))
missing = sorted(c for c, h in table.items()
                 if c not in TOPICS and c not in INTERNAL and c not in UNDOCUMENTED
                 and h != "SA_NOT_IMP")
check("every typed command has SD card/help/<command>.txt", not missing,
      "no help for: " + ", ".join(missing))
stale = sorted(c for c in INTERNAL | UNDOCUMENTED if c not in table or c in TOPICS)
check("INTERNAL and UNDOCUMENTED list only commands with no help file", not stale,
      "take out: " + ", ".join(stale))

print("config.ini keys are documented")
keys = config_keys()
check("LOAD_CONFIG's default_values were found", len(keys) > 10, "%d keys" % len(keys))
cfg = read(os.path.join(HELP, "config.txt"))
d1 = appendix_d1()
check("every key is in help/config.txt", all(k in cfg for k in keys),
      "missing: " + ", ".join(k for k in keys if k not in cfg))
check("every key is in the manual's Appendix D.1", all(k in d1 for k in keys),
      "missing: " + ", ".join(k for k in keys if k not in d1))

print("help files fit the 2068's screen")
chars, breaks = [], []
for topic, name in sorted(TOPICS.items()):
    text = read(os.path.join(HELP, name))
    for n, line in enumerate(re.split(r"\r\n|\r|\n", text), 1):
        odd = [c for c in line if not " " <= c <= "~"]
        if odd:
            chars.append("%s:%d %r" % (name, n, "".join(sorted(set(odd)))))
        cols = bad_breaks(line.replace("\\*", "*"))
        if cols:
            breaks.append("%s:%d at column %s" % (name, n, cols[0]))
check("printable ASCII only (no tabs)", not chars, "; ".join(chars))
check("long lines break between words every %d columns" % WIDTH, not breaks,
      "; ".join(breaks))

print("cross-references have help files")
dangling = []
for topic, name in sorted(TOPICS.items()):
    for ref in see_also(read(os.path.join(HELP, name))):
        if ref.lower() not in TOPICS:
            dangling.append("%s -> %s" % (name, ref))
check('every "See also:" name has a help file', not dangling, "; ".join(dangling))
names = summary_names()
check("the built-in summary's topic list was found", len(names) > 10, repr(names))
gone = [n for n in names if n.lower() not in TOPICS]
check("every topic the built-in summary names has a help file", not gone,
      ", ".join(gone))

# The parsers on known text, so a pass above means something.
print("self-checks")
check("see_also reads a two-line list",
      see_also("x\n\nSee also: A, b$,\nc\n\nmore") == ["A", "b$", "c"],
      repr(see_also("x\n\nSee also: A, b$,\nc\n\nmore")))
check("bad_breaks: padded and comma breaks pass, a split word fails",
      bad_breaks("See also: GOSUB, CONTINUE, STOP,ONERR") == []
      and bad_breaks("x" * 31 + " " + "y" * 5) == []
      and bad_breaks("x" * 40) == [32])

print()
if FAILS:
    print("%d FAILED" % len(FAILS))
    sys.exit(1)
print("ALL PASS")
