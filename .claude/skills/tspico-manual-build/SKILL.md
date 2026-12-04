---
name: tspico-manual-build
description: Build, check and deliver the TS-Pico user manual and its quick guides as PDFs with tools/manual-pdf/make.sh, including the v3 card's edition (BOARD=v3) and the print-on-demand files for Amazon KDP and Lulu coil binding (PRINT=1). Use this whenever someone wants the manual PDFs rebuilt or previewed, a booklet or Quick Start/Quick Reference to print, fresh files for KDP or Lulu, to see how a manual edit looks on the page, or when make.sh, book.py, quick.py, print.css or the manual workflow fails or needs changing. Also use after editing docs/manual/user-manual.md, quick-start.md or quick-reference.md, even if nobody asked for PDFs, to check the edit still builds.
---

# Building the TS-Pico manual

One script, `tools/manual-pdf/make.sh`, turns the Markdown in `docs/manual/`
into every printed form of the manual. CI runs the same script, so a build
that works here works in `manual.yml`, `pages.yml` and `release.yml`. This
skill is about running it, checking what it made, and handing the files over;
the comments at the top of `make.sh`, `book.py` and `quick.py` are the
authority on details, so read them when something here seems out of date.

## What to build

Pick the run from what the person wants; each run takes well under a minute.

| They want | Command | Files (in OUTDIR) |
|---|---|---|
| The published manual and quick guides (default) | `tools/manual-pdf/make.sh [OUTDIR]` | `user-manual-half-letter.pdf` (read on screen), `user-manual-saddle-stitch-letter.pdf` (print and staple), `quick-start-half-letter.pdf`, `quick-start-saddle-stitch-letter.pdf`, `quick-reference-card-letter.pdf` |
| The v3 card's edition | `BOARD=v3 tools/manual-pdf/make.sh [OUTDIR]` | the same set with `-v3` in the names |
| Files for KDP / Lulu | `PRINT=1 tools/manual-pdf/make.sh [OUTDIR]` | `user-manual-print-interior.pdf`, `user-manual-kdp-cover.pdf`, `user-manual-lulu-coil-cover.pdf` |

- OUTDIR defaults to `build/manual-pdf` (ignored by git). With `PRINT=1` and
  no OUTDIR the files go straight to `~/Desktop`, because they are about to be
  uploaded by hand; say so, since it overwrites the Desktop copies.
- `PRINT=1` takes `PAPER=white|cream` (default white) for the KDP spine width,
  and `GUTTER` (inches, default 0.8) for the interior's inside margin. The
  paper must match what is chosen in KDP, or the spine won't line up.
- `BOARD=v3` is unpublished until the card ships: hand it over as a preview,
  never put it on the site or a release.
- Run from the repo root of a checkout or worktree. Needs pandoc 2.19+,
  Chrome or Chromium (`CHROME=` if it isn't found) and Python 3 with pypdf.

## Before building: the fast checks

These are what CI runs first, and they explain most failures in seconds
rather than after a Chrome print:

```bash
python3 src/test/manual_variants_hosttest.py
python3 src/test/manual_links_hosttest.py
```

- **Variants.** Passages for one board sit between `<!-- v2 -->` …
  `<!-- /v2 -->` or `<!-- v3 -->` … `<!-- /v3 -->` lines (own lines, no
  nesting). The published (v2) manual must not mention the v3 card; the test
  checks that.
- **Section links.** "(7.1)", "Chapter 7", "Appendix D" become links at build
  time (`tools/manual-links.py`); the source stays plain. After adding text
  with version numbers in it, run `python3 tools/manual-links.py --list
  docs/manual/user-manual.md` and look for a version wrongly linked as a
  section.

## Reading a failed build

The scripts stop with a sentence that names the problem. The common ones:

- **"the Quick Start Guide is N pages, not 8: a section runs over its page"**:
  each `##` section of `quick-start.md` must fit one half-letter page, and
  there are exactly six. Shorten that section; don't change the layout to make
  room.
- **"the Quick Reference Guide runs over: PAGE by Npx"**: the card is one
  letter sheet folded in half, three pages of text in two columns each
  (`inside-left`, `inside-right`, `back`, each started by a
  `<!-- panel: NAME -->` comment in `quick-reference.md`). Move a `##`
  section to a page with room before cutting words; the rendered card shows
  which page has space at the foot of its second column.
- **"<chapter> moved: page N, expected M"**: the two-pass build (book.py)
  put a chapter somewhere other than where pass 1 measured it. Usually a
  picture or table near a chapter start changed height between passes; rerun
  once, then look at what sits at the end of the chapter before.
- **"GUTTER: print.css margins not found"**: someone edited the `@page :left`
  / `:right` lines in `print.css`, and `make.sh`'s `sed` no longer matches
  them. Update the patterns in `make.sh` with the CSS.
- **"Chrome produced no …"**: Chrome is missing, or another headless Chrome
  is wedged; set `CHROME` or quit the stray process.

## Checking what it made

Don't hand over PDFs nobody has looked at. Run the bundled proof script on
the output folder:

```bash
python3 .claude/skills/tspico-manual-build/scripts/proof.py OUTDIR [--pages 1,5,9] [--out DIR]
```

It prints each PDF's page count and page size, checks the print files'
geometry (interior 5.5 × 8.5 in with an even page count; Lulu coil cover
11.25 × 8.75 in; KDP cover 11.25 in plus the spine), and renders each cover
plus the pages you name to PNG (default: a scratch folder; pass `--out`).
Look at the PNGs: the covers, the first chapter opener, and whatever page the
edit touched. For an edit, compare the page count with the previous build's;
a jump of a page or more usually means a chapter now opens one spread later.

- On Linux (CI) the manual runs about one page longer than on macOS, from
  font fallback. The published PDFs are CI's, so a one-page difference
  between local and CI isn't a bug.
- A BASIC program an edit added should run before it goes out in a PDF:
  tokenize it with the vendored `tools/zmakebas/zmakebas` (it knows the
  2068's keywords, such as ON ERR) and run it in the emulator harness,
  `tools/emu/session.py`.

## Handing the files over

- **To look at:** send the half-letter PDF (or the page PNGs) and name the
  folder they're in. A worktree's `build/` goes away with the worktree, so for
  anything the person will keep, copy it out (Desktop, or where they say).
- **For KDP and Lulu:** `PRINT=1` already puts them on the Desktop. Remind
  them which file goes where: interior to both; `kdp-cover` to KDP (trim
  5.5 × 8.5, black ink, the PAPER used, no bleed on the interior);
  `lulu-coil-cover` to Lulu (Digest, Coil Bound). Order a proof after any
  change that moves pages.
- **Published copies** are built by CI, not uploaded by hand:
  `pages.yml` puts the PDFs on the website (`site/manual/`) after a merge to
  main, `release.yml` attaches them to a tagged release, and `manual.yml`
  keeps 7-day artifacts (`tspico-manual-pdf`, `tspico-manual-print`,
  `tspico-manual-v3`) for any push that touches the manual. To get CI's
  files: `gh run download <run-id> -n tspico-manual-print`.

## Changing the build itself

`make.sh`, `book.py`, `quick.py`, `manual.lua`, the CSS and `manual.yml` are
described in the programmer's reference (`docs/reference/firmware/boot.md`,
the manual workflow section), and `manual.yml` has a stamp row in
`docs/reference/README.md`. A change to any of them updates that section in
the same PR, then `python3 src/test/reference_hosttest.py` (re-stamp with
`--stamp` only after re-reading the section). Also update the comment at the
top of the script you changed: those comments are the usage docs. Build all
three runs (default, `BOARD=v3`, `PRINT=1`) before pushing, since one script
serves all of them.

How the manual is written (voice, keyword-first commands, US spelling,
which versions public docs may name) is outside this skill; it covers
turning the words into PDFs.
