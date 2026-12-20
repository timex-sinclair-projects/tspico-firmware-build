# tspico.py part 7 — the ROM's disk commands on the Pico: CAT, COPY, MOVE, ERASE, FORMAT, LIST, the label, the Megabank's `r:` RAM disk, `f:` files, the channels

Source: [`src/TS/tspico.py`](../../../src/TS/tspico.py), lines 2988–4856.
The Z80 side is [rom/exrom-fdd.md](../rom/exrom-fdd.md)
([`src/rom/fdd/fddcmd.asm`](../../../src/rom/fdd/fddcmd.asm)).

The ROM gives the four stock disk keywords (CAT, MOVE, ERASE, FORMAT) a
meaning, gives COPY a file form beside its printer one and LIST one beside
its program one, adds `RESTORE #n` (which reaches the Pico as an ordinary
TAB, [channels.md](channels.md#channels_seekself-ch-n)), adds `f:` names to SAVE, LOAD, VERIFY and MERGE, and adds `f:` and
`d:` and `x:` channels (and the v3 card's `v:`) to OPEN # and CLOSE #. None of that is new wire protocol: the
ROM's module at EXROM 3000h turns each statement into an ordinary `'B'`
command whose text starts `tpi:`, and the handlers in this part of
`tspico.py` answer it. The handlers are thin: the rules live in three pure
modules tested on the host, [catalog.py](catalog.md) (names, paths,
listings), [native.py](native.md) (the +3DOS header) and
[channels.py](channels.md) (streams, records, text conversion), and this
part does the SD access, the bus answer and the bookkeeping around them.
[DISK_COMMANDS_SPEC.md](../../DISK_COMMANDS_SPEC.md) is the contract these
handlers implement; [FDD_COMMANDS_DESIGN.md](../../FDD_COMMANDS_DESIGN.md)
is the ROM mechanism; [ROM_CHANGES.md](../../ROM_CHANGES.md) lists the disk
module's patches.

## Map of the file

| Lines | What | Chapter |
|---|---|---|
| 2988–3084 | `CATALOG`, `CATALOG_TEXT` — CAT and `SAVE "tpi:dir <arg>"` | here |
| 3093–3201 | `SD_CALL`, `SD_FREE`, `SD_QUIET`, `SD_NEEDED`, `NO_CARD_REPLY`, `REFRESH_IF`, `PROMPT_EACH` | [tspico-bus.md](tspico-bus.md), [tspico-state.md](tspico-state.md), [tspico-messages.md](tspico-messages.md) |
| 3204–3590 | `DISK_COPY` … `DISK_REN_WORK` — COPY, ERASE, FORMAT, LIST, the label and MOVE | here |
| 4320–4323 | `NATIVE_TAP`, `MOD_CODE`, `MOD_SCREEN`, `MOD_DATA`, `MOD_LINE`, `KIND` | [tspico-state.md](tspico-state.md) |
| 4326–4435 | `NATIVE_OPEN`, `NATIVE_SAVE_TARGET`, `NATIVE_LOAD_PREP` — `SAVE`/`LOAD "f:path"` | here |
| 4451–4484 | `SD_FS`; `CHANNELS`, `CH_STATUS` | here; [tspico-state.md](tspico-state.md) |
| 4487–4519 | `CH_READY`, `CH_REPLY`, `CH_CALL` | [tspico-bus.md](tspico-bus.md) |
| 4522–4856 | `DIR_NAMES`, `CH_OPEN`, `SCREEN_LINES`, `CH_CAT`, `CH_NOCARD_PATH`, `X_RUN`, `CH_WRITE`, `CH_READ`, `CH_CLOSE` — the channel commands | here |

## The two sides of every command

The table says, for each statement, what the ROM sends and which handler
answers. The strings are the `CMD_*` constants at the end of `fddcmd.asm`;
the ROM sends every one as a `'B'` command with T-ADDR 0, so `PROCESS_CMD`
([tspico-dispatch.md](tspico-dispatch.md)) looks the word up in `SA_funct`
([tspico-commands.md](tspico-commands.md)) and calls the handler with the
ten-byte pre-header and the decoded body. PMR1 and PMR2 are the pre-header's
bytes 3–4 and 5–6, read with `PARAMS(pre)` ([tspico-files.md](tspico-files.md)).

| Statement | The ROM sends | PMR1 | PMR2 | Handler | Answer |
|---|---|---|---|---|---|
| **CAT** | `tpi:dir` | 0 | 0 | `DIR` ([tspico-commands.md](tspico-commands.md)) | the cached listing, function 86h |
| **CAT ""** | `tpi:idir` (ROM 2.4: `tpi:tapdir`) | 0 | 0 | `IDIR` ([tspico-commands.md](tspico-commands.md)) | the menu of files to mount, 86h |
| **CAT ">"** | `tpi:dir >` | 0 | 0 | `DIR` → `TAPDIR` ([tspico-commands.md](tspico-commands.md)) | the mounted TAP's blocks, 86h |
| **CAT x$** | `tpi:dir x` | 0 | 0 | `DIR` → [`CATALOG`](#catalogarg) | a listing (86h) or a status |
| **MOVE TO x$** | `tpi:cd x` (`"-"`: `tpi:cd -`, the previous folder); `""` sends `tpi:cd` | 0 | 0 | `CDIR` ([tspico-commands.md](tspico-commands.md)) | a status; for `""`, the folder menu |
| **MOVE a$ TO b$** | `tpi:ren a\|b` | 0 | 0 | [`DISK_REN`](#disk_renpre-cmd) | a status |
| **COPY a$ TO b$** | `tpi:copy a\|b` | 0 | 0 | [`DISK_COPY`](#disk_copypre-cmd) | a status, or one row per file (86h) |
| **ERASE x$** | `tpi:erase x` | 0 | 0 | [`DISK_ERASE`](#disk_erasepre-cmd) | a status, or a Y/N prompt per match (86h) |
| **FORMAT x$** | `tpi:format x` | 0 | 0 | [`DISK_FORMAT`](#disk_formatpre-cmd) | a status |
| **SAVE/LOAD/VERIFY/MERGE "f:path"** | `tpi:fopen path` | op + 256 × token | the session id | [`NATIVE_OPEN`](#native_openpre-cmd) | a status; for a SAVE over a file, a Y/N prompt on the lower screen (88h) |
| **OPEN #n,"f:path"[,mode[,len]]** | `tpi:chopen mode path` | stream n | record length (0 = stream) | [`CH_OPEN`](#ch_openpre-cmd) | a bare status |
| **OPEN #n,"d:spec"** | `tpi:chopen r d:spec` | stream n | 0 | [`CH_OPEN`](#ch_openpre-cmd) | a bare status |
| **OPEN #n,"v:"[,mode]** (the v3 card's speech) | `tpi:chopen mode v:` | stream n | 0 | [`CH_OPEN`](#ch_openpre-cmd) | a bare status |
| **OPEN #n,"x:"[,mode]** (commands, #404) | `tpi:chopen mode x:` | stream n | 0 | [`CH_OPEN`](#ch_openpre-cmd) | a bare status |
| **PRINT #n;…** (the driver's flush) | `tpi:chwr <hex>` | stream n | 0 | [`CH_WRITE`](#ch_writepre-cmd) | a bare status |
| **INPUT #n / INKEY$ #n** (the driver's fetch) | `tpi:chrd` | stream n | bytes wanted (255) | [`CH_READ`](#ch_readpre-cmd) | status 1, count, bytes, XOR; or status 7 |
| **CLOSE #n** | `tpi:chclose` | stream n | 0 | [`CH_CLOSE`](#ch_closepre-cmd) | a bare status |
| **CAT #n**, **CAT #n;x$** (#404) | `tpi:chcat` or `tpi:chcat x` | stream n | 1 when a string came, else 0 | [`CH_CAT`](#ch_catpre-cmd) | a bare status; the listing is written into the file |

**How the ROM sends them.** The four keywords, COPY's file form and `tpi:cd` go through the
stock `SAVE "tpi:…"` machinery: `FDD_MAIN` (`FDD_COPY` for COPY) builds the text in the
calculator-stack workspace and `TPI_SEND` enters `SESSION_SETUP` past its
5–31 character name gate (`SESSION_NAMED`, 1AACh), so an argument may be 64
characters (`MAX_ARG`; longer, or empty, is Report F in the ROM and nothing
is sent). The stock function chain then shows the answer, so these commands
may print. `tpi:fopen` (`SEND_FOPEN`) and the channel commands (`CH_SEND`)
are sent by hand through the Pico Interface BIOS, because they go out in the
middle of a statement: pre-header `'B'`, 00h, BANK, PMR1 (two bytes), PMR2
(two bytes), LEN, 00h, XOR; then the preloaded status is read and the ROM
waits READY (`BIOS_WF_NPH`); then the body `'D'`, LEN, 00h, the text, XOR.
After the body, `SEND_FOPEN` and `CH_STATUS` call `BIOS_C_END` (`C_END2` in the
disk module) and raise the report of an error status through `C_FAIL`;
`CH_FETCH` reads the `tpi:chrd` data phase itself.

**What the Pico answers.** A plain status is one byte below 80h, written
with `CMD_PUT` and followed by READY; `SEND_MSG` sends that, or, when
`TSP.VERBOSE` is on or the message is forced, function 81h with the status
and the text ([tspico-messages.md](tspico-messages.md), PROTOCOL
[§5.3–5.4](../../PROTOCOL.md)). A listing or a per-file report goes through
`SEND_MSG2`: function 86h, the status, then pages with the "Scroll? (Y/n)"
prompt. ERASE's per-match prompts are one 86h loop built by `PROMPT_EACH`;
the "Replace x? (Y/N)" prompt before an `f:` SAVE is function 88h, the
same loop on the lower screen. The channel commands
answer with the bare status alone, whatever VERBOSE says, because a printed
message would move the ROM's current channel mid-statement (`CH_REPLY`).
`tpi:chrd` is the one command with a data phase: status 1, a count, the
bytes and their XOR, read blind by the ROM (`CH_READ`).

**The bus and the card.** The SD card shares GPIO 2–4 with the 2068 bus, so
a handler runs its card work inside `SD_CALL` (or `CH_CALL`, which also
turns a `ChannelError` into its status): `ACTIVATE_SD` parks the bus state
machine, the work runs, `DEACTIVATE_SD` and `ACTIVATE_MQ` rebuild
`TS_IO_DUAL` with the Y register at BUSY and TX empty, and only then does
the handler queue its answer and say READY. No file stays open between
commands. `CATALOG` brackets its own access the same way. The disk keywords
answer with `MQ_READY` (Y = FFh, READY and IDLE); the channel commands,
and the `r:` statements' bare statuses (`tpi:ropen`, `tpi:rblk`), answer
with `CH_READY` (F7h, READY without IDLE): the ROM's channel driver and
`R_BLOCK` send their next command the moment they have the answer, and `CH_SEND` waits up
to ~1 s for IDLE before its SYNC. `PROCESS_CMD`'s tail is what sets IDLE,
after draining and the pre-load. With IDLE already up, the SYNC landed while
the tail was still running and the pre-header behind it was lost (Report T;
[tspico-bus.md](tspico-bus.md), PROTOCOL [§5.6](../../PROTOCOL.md), §13
"A reply the ROM answers straight away must say READY, not IDLE").

**State between calls.** `TSP.cur_path` is the directory every path resolves
from; `TSP.f_name`, `TSP.offset_tbl` and `TSP.tap_idx` are the mounted TAP,
which ERASE, `tpi:ren` and an `f:` SAVE refuse to touch; `files` is the
current folder's index that `REFRESH_IF` keeps current;
`TSP.native` is the arm `tpi:fopen` leaves for the SAVE or LOAD transaction
of the same session, and `NATIVE_TAP` the one-shot tape in flash it points
at; `CHANNELS` holds each open stream's path and position
([tspico-state.md](tspico-state.md)).

## CAT: tpi:dir with an argument

### `CATALOG(arg)`

Lists what `arg` names: another directory, the entries matching a pattern
in its last component, or the blocks of a TAP file. It is the one
implementation behind CAT x$ and `SAVE "tpi:dir x"` (spec
[§2](../../DISK_COMMANDS_SPEC.md)); bare CAT is `DIR`'s cached `lista`
([tspico-commands.md](tspico-commands.md)), `CAT ">"` is `TAPDIR` (through
`DIR`, so it never gets here) and `CAT ""` is `IDIR`.

1. Lights the LED and calls `ACTIVATE_SD()`: the card is mounted and the bus
   state machine replaced by `NULL_SM`.
2. Calls [`CATALOG_TEXT(arg)`](#catalog_textarg). An `OSError` from the card
   becomes `"SD card error"` with status 3 (F), logged at level 2.
3. In `finally`: `DEACTIVATE_SD()`, `ACTIVATE_MQ()`. The bus state machine is
   rebuilt with Y = BUSY and an empty TX FIFO.
4. Status 1: `SEND_MSG2(CAT_COLOUR(msg), 1, False, True)` — function 86h,
   the listing in CAT's colors, keywords not expanded, paged with "Scroll?".
   Any other status: the message is logged (level 1) and `SEND_MSG(msg, arg,
   st)` answers with the status byte, or with function 81h and
   `msg`, CR, `arg` when VERBOSE is on.
5. LED off.

It brackets the SD access itself instead of using `SD_CALL` because a card
error here is answered as `"SD card error"`/F, and a missing card never
reaches it: `TPI:DIR` is not in `SD_FREE`, so `PROCESS_CMD`'s `SD_NEEDED`
check answers `NO_CARD_REPLY` first ([tspico-bus.md](tspico-bus.md)).

Takes `arg`, the text after `tpi:dir `, already stripped by `DIR`. Returns
nothing. Reads `TSP.cur_path`, `TSP.f_name`, `TSP.offset_tbl`,
`TSP.tap_idx` and `files` through `CATALOG_TEXT`; writes nothing but the
bus. Called by `DIR` when PMR1 is 0 and an argument is present. `ZX_TPI`
(ZX ROM v4's `SAVE "tpi:dir"`, [tspico-dispatch.md](tspico-dispatch.md))
calls `CATALOG_TEXT` directly inside its own SD bracket.

Pinned by `src/test/catalog_hosttest.py` (`test_dir`): the card is activated
and handed back on every path, errors included; "no match", a missing name,
a path above the root, a pattern under a file and an empty directory are all
Report F; the listing is whole 32-character rows.

### `CATALOG_TEXT(arg)`

Builds the listing text for `CATALOG`. The SD card must be active. Returns
`(text, status)`; a card error propagates as `OSError`.

1. `catalog.split_arg(arg)` gives `(where, pat)`: `pat` is the last path
   component when it holds `*` or `?`, else `None`.
   `catalog.resolve(TSP.cur_path, where)` gives the real path, or `None`
   when the path climbs above the root: `"Not found: <arg>"`, F.
2. `os.stat(real)`: an `OSError` is `"Not found: <arg>"`, F. Bit 14 of the mode
   says whether it is a directory.
3. **One file, no pattern.** If its name ends `.TAP` (any case): the block
   table is the mounted file's live `TSP.offset_tbl` with `TSP.tap_idx` as
   the position when `TSP.f_name` is this file (case-insensitive) and the
   table is non-empty, otherwise `catalog.tap_table` over the file on the
   card, with no position. Four header rows of 32 characters — `"File:"` +
   the public path shortened to 27; `"<n> blocks"`, `", mounted"` when the
   live table was used; `"Blk Type         Len  Name      "`; 32 dashes —
   then `catalog.tap_header_rows(tbl, cur, orphans=True)`, or
   `"<empty file>\r"` when there are none. Returns that, status 1.
   Any other file: its name is replaced by the name as stored (a scan of
   the parent's `os.ilistdir`, case-insensitive), `entries` is that one
   `(name, False, size)` and the path shown is the parent's.
4. **A directory, or a pattern.** A pattern under a file is
   `"Not a directory: <where>"`, F. `entries = catalog.select(os.ilistdir(real),
   pat)`: directories, then files, then (bare listing only) the types `DIR`
   does not index. Nothing: `"No match for <pat>"` or `"Directory is empty"`,
   F.
5. The index column: only when the listed directory is `TSP.cur_path`
   (case-insensitive) is `index_of(name)` the position of the name in
   `files`, the list `DIR_FILES` built; elsewhere every index is blank.
   Both lists come from `os.ilistdir()` of the same folder, so a name
   matches exactly and in the same order: `index_of` searches on from its
   last match, once round, so a whole folder is one pass. (It made an
   upper-case copy of `files` and searched it twice per row, #384.)
   Line 2 is `"<pat>: "` (if any) + `catalog.counts(nf, nd)`, the numbers of files and folders in `entries`. The text
   is `DIR_HEADER(line2, path)` ([tspico-files.md](tspico-files.md): four
   32-character rows, `Path:` first) followed by
   `catalog.dir_rows(entries, index_of, shorten_filename)`.

Names pass through `xstr` ([tspico-files.md](tspico-files.md)), which is
`catalog.screen_name`: a character the 2068 cannot print or type becomes
`?`. The rows carry no CR: the 32-column screen wraps them, and
`CAT_COLOUR` recognizes the layout by the `Path:` prefix and the 128-byte
header. A TAP listing starts `File:` and goes through `CAT_COLOUR`
unchanged.

Pinned by `catalog_hosttest.py`: matches carry the `LOAD "tpi:n"` index;
the count line and its plurals; every match including unindexed types and
directories, never dotfiles or `dirinfo.tap`; another directory lists with
no indices, other types after the `DIR` types; an absolute path with a
pattern; a TAP's blocks with its headerless block and no position mark; the
mounted TAP from its live table with `>` on the position; a file typed in
lower case listed by its stored name; from a subdirectory, `../*.tzx` lists
the parent unindexed.

## COPY, ERASE, FORMAT, LIST, the label and MOVE

The comment at lines 3087–3091 states the rules all four share: paths resolve
like CAT's, nothing overwrites, and an existing target is Report F (spec
[§3](../../DISK_COMMANDS_SPEC.md)). Report Q is for a request that cannot
be carried out (the mounted file, the current directory, a directory as a
copy source); Report F for a name (missing, above the root, not allowed).
`src/test/disk_cmds_hosttest.py` runs these handlers against a temporary
directory with FAT's case-insensitive names.

### `DISK_COPY(pre, cmd)`

COPY a$ TO b$ — `tpi:copy a|b`. Copies a file to a new name or into a
directory, or every file matching a pattern into a directory. The source
is never touched.

1. `catalog.split_pair(getArgs(cmd))` splits on `|`, or on a single space
   when typed by hand. Either half missing: `"Copy needs a source and a
   destination"`, Q.
2. LED on; `SD_CALL(DISK_COPY_WORK, a, b)`; LED off.
3. Status 1 with a list: `SEND_MSG2("".join(rows), 1, False)` — the
   pattern case, one 32-character row per file, keywords not expanded.
   Otherwise `SEND_MSG(msg, "", st)`, logged at level 1 when it is an error.

`pre` is not used. On the ROM side `TWO_NAMES` (COPY's way into
`FDD_MOVE`) pops both strings, builds `CMD_COPY` + source + `'|'` +
destination and sends it through `TPI_SEND`;
`|` cannot occur in a FAT name, so it is a safe separator.

Pinned by `disk_cmds_hosttest.py` (`test_copy`): file to new name, whole
contents, source untouched, listing refreshed; file into a directory keeps
its name; existing target F and not overwritten; missing source F; a
directory as source Q; missing destination directory F; pattern into a
directory lists each file as `copied`, and `exists` the second time;
pattern to a file Q; no match F; above the root F; one name only Q; typed
with a space and absolute paths, the copy keeps the stored name.

### `DISK_COPY_WORK(a, b)`

The copy, with the SD card active. Returns `(message, status)` or
`(rows, 1)`.

1. `split_arg(a)`; `dst = resolve(cur, b)`, `None` → `"Not found: b"`, F.
   `dst_is_dir = dir_exists(dst)`.
2. **Pattern.** The source directory must resolve and exist (`"Not found:
   a"`, F) and the destination must be a directory (`"Copy them to a
   directory"`, Q). Jobs are the directory's entries sorted
   case-insensitively, skipping directories, `dirinfo.tap`, non-matches and
   dot names unless the pattern starts with a dot; each goes to `dst/<name>`.
   No jobs: `"No match for <pat>"`, F.
3. **One name.** The source must be a file (`"Not found: a"`, F; a directory
   is `"Can't copy a directory"`, Q). Its name is taken as stored, not as
   typed. The job's target is `dst/<name>` when `dst` is a directory, else
   `dst`.
4. For each job: the same file (case-insensitive) is `same file`; an
   existing file or directory at the target is `exists`; a missing parent is
   `no such dir`; otherwise `COPY_FILE(s, d)` ([tspico-files.md](tspico-files.md):
   512-byte chunks, the LED toggling, `WAIT_CORE1` first) and on failure the
   partial target is removed (`copy failed`). Each successful target's parent
   is remembered for `REFRESH_IF`.
5. One name: `REFRESH_IF` runs and the answer is `"Copied <name>"` (1),
   `"Copy failed: <name>"` (Q) or `"<public target>: <why>"` (F). Pattern:
   each row is `"%-32s"` of the name shortened to 18, a space and the word,
   cut to 32; after the loop `REFRESH_IF(*touched)` rebuilds `files` and
   `lista` if the current folder received a copy.

Reads `TSP.cur_path`; writes files on the card and, through `REFRESH_IF`,
the folder caches. Beware: `COPY_FILE` returns `False` on any exception,
including a full card; the half-written target is deleted but the row
only says `copy failed`, and the reason is not logged here.

### `DISK_ERASE(pre, cmd)`

ERASE x$ — `tpi:erase x`. Deletes one file (no prompt), the files matching
a pattern (a Y/N prompt each), or an empty directory (`dir/`).

1. `arg = getArgs(cmd).strip()`; empty: `"Name required"`, Q.
2. No wildcard: `SD_CALL(DISK_ERASE_ONE, arg)`; an error is logged;
   `SEND_MSG(msg, "", st)` — a status alone unless VERBOSE.
3. A pattern: `SD_CALL(DISK_ERASE_MATCHES, where, pat)` lists the files
   first; an error (no such directory, no match) is sent and that is all.
4. `PROMPT_EACH(["Erase <public path, shortened to 20> (Y/N)?" …])`
   ([tspico-messages.md](tspico-messages.md)): one function-86h exchange,
   one prompt per file, the bus active and the card not. It returns the
   indexes answered Y; any other key, N included, skips that file and the
   questions go on (#227; with ROM 2.2, N ended the whole exchange).
5. If anything was chosen: `SD_CALL(DISK_ERASE_LIST, [...])`. Nothing more
   is sent: the 86h exchange carried the status, and the per-file results
   go to the log only.

The order — list, then ask, then erase — is forced by the pins: the card
and the 2068 link cannot be active at once, so the whole prompt exchange
happens between two SD sessions (spec §3, "N skips, like any key but
Y"). Pinned by `disk_cmds_hosttest.py` (`test_erase`): a file goes
with no prompt and a `SEND_MSG` answer; missing F; a directory without `/`
Q and kept; a non-empty directory Q; an empty directory (bar `dirinfo.tap`)
removed; the current directory's parent Q; the
mounted file Q; a pattern asks one prompt per match, sorted, erases only
those answered Y, and sends nothing after the exchange; no match F with no
prompt. `test_prompt_each` pins `PROMPT_EACH`'s byte sequence.

### `DISK_ERASE_ONE(arg)`

One file, or one empty directory when `arg` ends in `/`. SD active.
Returns `(message, status)`.

- Resolves `arg` (without its trailing `/`); `None`: `"Not found"`, F.
- **Directory.** Not a directory: F. `catalog.within(cur, real)` — the
  current directory or one of its parents: `"Can't erase the current
  directory"`, Q. `real/dirinfo.tap` is removed first (the folder's listing
  tape, made by `LOAD "tpi:dirinfo.tap"` since #384 and by older firmware on
  every listing, does not make a directory non-empty), then `os.rmdir`; an `OSError`
  is `"Directory not empty"`, Q. `REFRESH_IF(parent)`,
  `"Erased <public>"`, 1.
- **File.** A directory named without `/`: `'A directory: ERASE "x/"'`, Q.
  Missing: F. The mounted file (`TSP.f_name`, case-insensitive): `"File is
  mounted"`, Q. `os.remove`, `REFRESH_IF(parent)`, `"Erased <public>"`, 1.

Writes the card and the folder caches. Reads `TSP.cur_path`,
`TSP.f_name`.

### `DISK_ERASE_MATCHES(where, pat)`

The real paths of the files a pattern names, SD active: the directory
`where` must resolve and exist (`"Not found: <where>"`, F); its entries,
sorted case-insensitively, keep only files that are not `dirinfo.tap`,
match `pat` (`catalog.match`) and are not dot names unless the pattern
starts with a dot. None: `"No match for <pat>"`, F. Returns `(list, 1)`.
Directories are never offered.

### `DISK_ERASE_LIST(paths)`

After the prompts, SD active: each path is removed, unless it is the
mounted file (kept, logged at level 1); an `OSError` is logged at level 2.
Then `REFRESH_IF` with every parent. Returns `(None, 1)`; nothing is sent
to the 2068.

### `DISK_FORMAT(pre, cmd)`

FORMAT x$ — `tpi:format x`. Makes an empty `.tap` and mounts it with
append on, the start of a new tape to SAVE into, or makes a directory when
the name ends in `/`. It never formats the card and never overwrites.
(`tpi:newtap`, which made the `.tap` alone, is gone: this does its job.)
`FORMAT ":name"` labels the card instead.

1. `arg` empty: `"Name required"`, Q.
2. Starts with `:`: `LABEL_SET` with the rest, stripped, or `"-"` (take the
   label off) when nothing is left; it answers, and that is all. So
   `FORMAT ":GAMES"` is `tpi:label GAMES` and `FORMAT ":"` is `tpi:label
   -`. Why FORMAT: a disk system's FORMAT is where a disk got its name, and
   it keeps a word out of the keyword list *(the user's choice, #349)*.
3. Ends in `/`: `SD_CALL(DISK_MAKE_DIR, arg.rstrip('/'))` and `SEND_MSG`.
4. Otherwise the base name gets `.tap` when it has no dot; a base name that
   is `.tap` alone (any case) is no name: `"Name required"`, F; an extension
   that is not `.TAP` is `'FORMAT makes "x.tap" or "dir/"'`, Q. So
   `a.b.tap` makes `a.b.tap`, and `v1.2` (a dot, no `.tap`) is Q.
5. `SD_CALL(DISK_NEW_TAP, arg)` returns the real path or an error
   (logged, sent).
6. `MOUNT_FILE(real)` ([tspico-files.md](tspico-files.md)), which does its
   own SD session; a false return is `"Made it, but can't mount it"`, Q.
7. `TSP.append = True`; `SEND_MSG("New .tap mounted: ", public_fname(), 1)`.

`FORMAT "/"` ends in `/`, so it reaches `DISK_MAKE_DIR` with an empty name,
which resolves to the current directory: `"Not allowed"` at the root,
`"Already exists"` elsewhere — F either way, and the card's file system is
never touched. Pinned by `disk_cmds_hosttest.py` (`test_format`): a name
without `.tap` makes an empty `new.tap`, mounted with append on; a
subdirectory path; an existing file F, not truncated, not mounted; not a
`.tap` Q; a missing directory F; `dir/` made, and F
the second time; `/` F. `commands_hosttest.py` (`test_format_tap`) pins
what `tpi:newtap` was tested for: mounted with append on; an existing name
in another case F, the file untouched, nothing mounted; `a.b.tap` not
`a.b.tap.tap` (#169); `.tap` alone F with nothing made.

### `DISK_NEW_TAP(name)`

An empty TAP, SD active. Returns `(real path, 1)` or `(message, status)`:
`None` from `resolve` is `"Not found"`, F; a base name that is empty or
holds a character outside `' '`–`'~'` or one of `: * ? \ | " < >` is
`"Name not allowed"`, F; an existing file or directory is `"Already
exists"`, F; a missing parent is `"Not found: <parent>"`, F. Creates the
file with `open(real, "wb")` and runs `REFRESH_IF(parent)`.

### `DISK_MAKE_DIR(name)`

`FORMAT "dir/"`, SD active. The root itself or a path above it is `"Not
allowed: <name>/"`, F; an existing name `"Already exists"`, F; a missing
parent `"Not found"`, F. `os.mkdir`, `REFRESH_IF(parent)`, `"Made <public>/"`, 1.

### `DISK_LIST(pre, cmd)`

`LIST x$` — `tpi:list x`: show a file. Text as itself, anything else as a
hex dump (`catalog.list_text`, [catalog.md](catalog.md#list_textdata-size-textnone)).
No name: `"Name required"`, Q (from the ROM, `LIST ""` never gets here:
the module's `FDD_ONE_ARG` refuses an empty name with F).
`SD_CALL(DISK_LIST_WORK, arg)`; an error status goes out with `SEND_MSG`,
the text with `SEND_MSG2(msg, st, False)`: paged, with "Scroll? (Y/n)"
between screens, and no keyword expansion (a byte that is a 2068 token
would otherwise print as the keyword). `TPI:LIST` was a reserved word
answered by `SA_NOT_IMP` before; it is not in `SD_FREE`, so the dispatcher
looks for a card first. Pinned by `commands_hosttest.py` (`test_list`): a
CR LF text file as itself; an 8-byte binary pattern as two hex rows; a
5000-byte binary shows its first 2048; a 12 001-byte file whose start is
text shows its first 8192, a later NUL as `?`; a folder Q, a missing file
F, a wildcard Q, no name Q; not in `SD_FREE`.

### `DISK_LIST_WORK(name)`

SD active. A name with a wildcard: `"LIST takes one file"`, Q. A
directory: `"A directory: <public>"`, Q. Missing, or above the root:
`"Not found: <name>"`, F. Otherwise reads the first `LIST_HEX_MAX` (2048)
bytes and decides with `is_text`; for text, reads on to `LIST_TEXT_MAX`
(8192). `gc.collect()`, then `(list_text(data, size, text), 1)`. Why the
start decides: reading 8 KB of a binary file to show 2 KB of it would cost
RAM for nothing, and a text file with a stray control code further on
still reads better as text (the code shows as `?`).

### `DISK_LABEL(pre, cmd)`

`tpi:label [name]`: the card's FAT volume label, the name Windows and
macOS show for it.

- **No name:** `TSP.sd_label` as `"Label: <label>"`, or `"No label"`,
  both forced (shown whatever `VERBOSE` says). It is the label read when
  the card was mounted (`SD_REVALIDATE`), so no card access.
- **A name:** `LABEL_SET`. `-` takes the label off.

Pinned by `commands_hosttest.py` (`test_label`): bare is "No label"; set,
then bare shows it; `FORMAT ":tspico"` sets `TSPICO`; `-` and `FORMAT ":"`
take it off; `a.b` and 12 characters are Q with nothing written; a driver
with no `writeblocks` is Q.

### `LABEL_SET(arg)`

`tpi:label` and `FORMAT ":name"`'s common part. `-` is `""` (off);
anything else through `catalog.label_clean`; None is `"Not a label: <arg>"`,
Q. Then `SD_CALL(DISK_LABEL_WORK, name)` and `SEND_MSG` with its answer.

### `DISK_LABEL_WORK(name)`

Writes the label, SD active.

1. `SD_DEV` without `writeblocks`: `"Can't label this card"`, Q. (The
   emulator's card, a host folder, has no raw blocks.)
2. `os.umount("/sd")`: FatFs keeps a sector of the root folder cached, and
   a write under it would be undone or overwritten by the next one it makes.
3. `catalog.write_label(SD_DEV, name)`; a `ValueError` (the root folder is
   full) is its message, Q. Whatever happens, `finally` mounts `SD_DEV` on
   `/sd` again and `os.chdir(TSP.cur_path)`, because `umount` left the
   current directory at `/`. An `OSError` (no FAT volume found, a write
   that failed) goes on up to `SD_CALL`.
4. `TSP.sd_label = name`, `TSP.sd_listing_ok = DIR_FILES()` (CAT's card
   line is built there), `"Label: <name>"` or `"Label taken off"`, 1; not
   forced, so verbose only.

Nothing the firmware holds open lives on `/sd` across commands (channels
reopen by path, the mounted TAP is served from its copy in flash), so the
remount loses nothing *(checked by reading the code, not on hardware)*.
Pinned (`test_label`): the label written, `TSP.sd_label` set, `umount`
then `mount`, the listing rebuilt.

### `DISK_REN(pre, cmd)`

MOVE a$ TO b$ — `tpi:ren a|b`: rename, or move into a directory (spec
§3). The ROM builds it as `DISK_COPY`'s, with `CMD_REN`. `split_pair` as `DISK_COPY`
(`"Rename needs two names"`, Q); `SD_CALL(DISK_REN_WORK, a, b)`;
`SEND_MSG(msg, "", st)`. Nothing is logged here.

### `DISK_REN_WORK(a, b)`

SD active. The source must exist (F). A directory that is the current one
or a parent of it: `"Can't rename the current directory"`, Q. The mounted
file, or a directory holding it (`catalog.within(TSP.f_name, src)`):
`"File is mounted"`, Q. The destination must resolve (F); an existing
directory means "into it", `dst/<basename of src>`. An existing target
`"Already exists"`, F; a missing parent `"Not found: b"`, F; a directory
into itself `"Can't move a directory into itself"`, Q. `os.rename`; `REFRESH_IF` with both
parents; `"Renamed to <public dst>"`, 1. Pinned by `test_cd_and_ren`:
rename, move into a directory, onto an existing name F, a directory into
itself Q, the mounted file Q.

## The Megabank's RAM disk: `r:` names

The comment at line 3593 and the Megabank spec's "The RAM disk" (the
TS-2068-Megabank repository, `docs/spec.md`; its phase 5). The file system
is [ramdisk.py](ramdisk.md); this part is its bus side and its commands.
Every `r:` command answers response function 89h, the mover
([PROTOCOL.md §6.3](../../PROTOCOL.md)): its operations, op 0, then the
command's ordinary answer (a status, a message, a listing). Only ROM 2.5
(`rom_id` 25h), the release ROM, has the mover; any other ROM would take
89h for an unknown function and give Report D, so an `r:` command from one is
refused first (`RD_NEEDS_ROM`). `ramdisk.py` is frozen into the v3 card's
build only (the RAM disk is v3-only: the spec, "Firmware"), so on a v2 board
an `r:` command from a 2.5 ROM is refused as well: "r: needs a v3 card", J
([`RD_NEEDS_V3`](#rd_needs_v3quietfalse)). In firmware 2.5.5 and before it
failed at `RD_START`'s import, and `PROCESS_CMD`'s catch-all answered the
bare status J with nothing in front of it (`FAIL_CMD`): seen on a 2068 with
a v2 board, 2026-12-08, as `SAVE "r:test"` and `CAT "r:"` ending in report
J on an otherwise empty screen.

| Statement | The ROM sends | Handler |
|---|---|---|
| SAVE/LOAD/VERIFY/MERGE "r:name" | `tpi:ropen name`, then `tpi:rblk <hex>` per block (phase 4's ROM) | [`RD_ROPEN`](#rd_ropenpre-cmd), [`RD_RBLK`](#rd_rblkpre-cmd) |
| CAT "r:" | `tpi:dir r:` | `DIR` → [`RD_CAT`](#rd_catarg) |
| ERASE "r:x" | `tpi:erase r:x` | `DISK_ERASE` → [`RD_ERASE`](#rd_erasearg) |
| FORMAT "r:[size]" | `tpi:format r:…` | `DISK_FORMAT` → [`RD_FORMAT`](#rd_formatarg) |
| MOVE "r:a" TO "r:b" | `tpi:ren r:a\|r:b` | `DISK_REN` → [`RD_REN`](#rd_rena-b) (MOVE with one `r:` side: Q) |
| COPY a TO b, either side `r:` | `tpi:copy a\|b` | `DISK_COPY` → [`RD_COPY`](#rd_copya-b) |
| SAVE "tpi:ram [backup\|restore name]" | `tpi:ram …` | [`RD_RAM`](#rd_rampre-cmd) |
| OPEN #s,"r:name"[,"mode"[,reclen]] | `tpi:rchopen <hex>` (phase 9) | [`RD_RCHOPEN`](#rd_rchopenpre-cmd) |
| PRINT #s past the extent | `tpi:rchgrow <hex>` | [`RD_RCHGROW`](#rd_rchgrowpre-cmd) |
| CLOSE #s | `tpi:rchclose <hex>` | [`RD_RCHCLOSE`](#rd_rchclosepre-cmd) |
| any of the others above | `tpi:rmask <hex>` first | [`RD_RMASK`](#rd_rmaskpre-cmd) |

Between OPEN and CLOSE the ROM reads and writes the file's bytes itself,
through a window chunk, with no exchange
([exrom-fdd.md](../rom/exrom-fdd.md#the-r-channels-rchanasm-phase-9)). Every
`r:` command carries the open-stream mask (bit *n*: stream *n* points at an
`R` record): the channel commands in their payload, the others in a
`tpi:rmask` sent just before. `RD_MASK` keeps it, `RD_START` hands it to the
disk, and `Disk.sync` closes a slot the 2068 no longer has open (NEW, a
reset), so its length reaches the directory.

`SD_NEEDED` asks [`RD_ONLY`](#rd_onlycmd_word-cmd_exec) first, so a command
with no card side works without a card.

| Name | Value | Meaning |
|---|---|---|
| `FN_MOVER` | 89h | response function 89h, sent in front of the first operation |
| `RD` | `None`, then a `ramdisk.Disk` | the RAM disk, made by `RD_START` on the first `r:` command and kept: its directory cache (at most 224 entries) lives as long as the firmware |
| `RD_MASK` | `None`, or the open-stream mask | set by every `r:` channel command and `tpi:rmask` (`RD_PAYLOAD`); `None` until the first: no slot is closed for want of a bit |
| `RD_OPEN` | `None`, or [name, mode, header, header served] | set by `tpi:ropen`, used and cleared by `tpi:rblk`: the open SAVE/LOAD/VERIFY/MERGE. The header is a SAVE's, between its two blocks; "served" stops a LOAD's second header request |
| `RD_CONFIRM_MS` | 60 000 | how long a FORMAT, ERASE pattern or restore waits to be repeated |
| `RD_IMAGE_EXT` | `".rdi"` | the extension `tpi:ram backup` and `restore` add to a name without one |
| `RD_REPLY_MS` | 10 000 | how long `RD_KEY` waits for the Z80's reply to an operation |

### `RD_MOVER`

The firmware's side of function 89h: the operations `ramdisk.Disk` calls
(the table in [ramdisk.md](ramdisk.md#disk)). One per command, made by
`RD_START`. The first operation goes out behind 89h; each later one goes out
once the Z80 has replied, which is when it waits for READY (the ROM's
`MOVER`, [exrom-fdd.md](../rom/exrom-fdd.md)). A refusal raises `RdError`;
a BREAK or a Z80 that stops raises `CmdAbort`, which `PROCESS_CMD` handles
as for any command.

### `RD_MOVER.__init__(self, err)`

`err` is `ramdisk.RdError` (passed in, so this class needs no import);
`first` is true until 89h has gone.

### `RD_MOVER._go(self, buf)`

An operation's bytes, with 89h in front if it is the first, by `CMD_SEND`:
the first bytes into TX, READY, the rest as the Z80 reads them.

### `RD_MOVER._rx(self, n)`

`n` bytes from the Z80 by `RX_BLOCK` (2 s for the first, 1 s between): op
4's data, XOR and reply, op 7's five bytes. A port-0Fh write or silence
raises `CmdAbort` with `RX_BLOCK`'s code (1 or 3).

### `RD_MOVER._st(self, st)`

A reply other than 1 as `RdError(J)`: 3 "No Megabank board", 4 "RAM disk:
out of range", 5 "RAM disk: transfer error".

### `RD_MOVER._w(*vals)`

Words, little-endian, as a bytearray.

### `RD_MOVER.info(self)`

Op 7: (found, BASE, SIZE, STATUS, VERSION).

### `RD_MOVER.read(self, n, page, off)`

Op 4: `n` bytes, then their XOR and the reply. The XOR is checked here (a
mismatch is reply 5). Returns a memoryview of the bytes.

### `RD_MOVER.write(self, data, page, off)`

Op 5: the parameters, the bytes and their XOR in one `CMD_SEND` (8K + 8
bytes at most from the file system), then the reply.

### `RD_MOVER.move(self, n, page, off, page2, off2)`

Op 6, then the reply.

### `RD_MOVER.copy_in(self, addr, n, page, off)`

Op 1, then the reply.

### `RD_MOVER.copy_out(self, addr, n, page, off)`

Op 2, then the reply.

### `RD_MOVER.compare(self, addr, n, page, off)`

Op 3: `True` for reply 1, `False` for 2, `RdError` for a refusal.

### `RD_MOVER.end(self)`

Op 0, if 89h went out at all, put in TX **without READY**: the Z80 is
waiting for READY, and the command's answer (`CH_REPLY`, `SEND_MSG`,
`SEND_MSG2`) goes in behind it and says READY itself. Saying READY with op
0 alone would let the Z80 read op 0 and then the answer's first byte from an
empty FIFO. If no operation went out (a refusal before the first), nothing:
the answer is the command's ordinary one.

### `RD_KEY()`

The Z80's reply to an operation: `RX_WORD` with `RD_REPLY_MS` (a 64K copy
takes under a second); silence or a port-0Fh write raises `CmdAbort` (3, 1).
Not `CMD_KEY`, which waits a day for a person.

### `RD_ARG(s)`

Whether `s` starts with `r:` (either case).

### `RD_ONLY(cmd_word, cmd_exec)`

For `SD_NEEDED`: true when the command touches the RAM disk and not the
card: `tpi:ropen`, `tpi:rblk`, `tpi:rmask`, `tpi:rchopen`, `tpi:rchgrow`,
`tpi:rchclose`, `tpi:ram` without `backup`/`restore`, and
`tpi:dir`, `tpi:erase`, `tpi:format` with an `r:` argument, `tpi:ren` and
`tpi:copy` with both sides `r:`.

### `RD_START()`

`None` unless `rom_id` is 25h or later. Otherwise imports `TS.ramdisk`, makes
`RD` the first time, gives it a new `RD_MOVER` and returns (disk, mover).

### `RD_NEEDS_ROM(quiet=False)`

"r: needs the Megabank ROM", J: as a forced message, or the bare status in
the middle of a statement (`CH_REPLY`).

### `RD_NEEDS_V3(quiet=False)`

Whether this build lacks the RAM disk, with the refusal sent if it does.
Tries `from TS import ramdisk`: on the v3 card it is there (and this is
then the module's first import) and the answer is `False`, nothing sent.
On a v2 board the import raises `ImportError`: "r: needs a v3 card" goes to
the log and to the 2068 as a forced message with J, or as the bare status
(`CH_REPLY`) when `quiet`, and the answer is `True`: the caller returns.
No 89h has gone out, so there is no op 0 to send.

Called first by `RD_RUN` (so by every `r:` command, with its `quiet`), by
`RD_ROPEN`, and by the four handlers that import `ramdisk` themselves
before they reach `RD_RUN`: `RD_ERASE`, `RD_FORMAT`, `RD_COPY` and `RD_RAM`.
It does not look at `rom_id`: a v2 board says "a v3 card" to an older ROM
as well, except from `tpi:ropen` and `tpi:rmask`, whose ROM check comes
first.

What a v2 board's owner sees: the message and report J from `CAT "r:"`,
ERASE, FORMAT, MOVE, COPY with an `r:` side, `SAVE "tpi:ram"`, and
SAVE/LOAD/VERIFY/MERGE `"r:name"` (at `tpi:ropen`). `OPEN #s,"r:name"`
gives report J alone: the stream commands' answers are read as one status
byte. Pinned by `src/test/rd_cmds_hosttest.py` ("A v2 board"), which takes
the module away; run in ZEsarUX with the firmware host started the same
way (2026-12-09: ROM 2.5 and the TS-Pico 64 image, each of `CAT "r:"`,
`SAVE "r:test"`, `LOAD "r:test"`, `FORMAT "r:"` and `SAVE "tpi:ram"`
printing the line above report J, and `CAT` of the card and `LIST` working
after them). On a 2068 with a v2 board the same day (CI's build of
`f910031`, the TS-Pico 64 image): `CAT "r:"` printed the message and
report J; the other commands were not tried there.

### `RD_RUN(work, quiet=False, listing=False)`

Every `r:` command's frame. `RD_NEEDS_V3` first (a v2 board: its answer and
nothing else). `RD_START` (or `RD_NEEDS_ROM`); `work(disk)`,
which runs the mover's operations and returns (text, status) or (text,
status, True) for a text shown whatever `TSP.VERBOSE` says; an `RdError` is
its message and status. Then `mover.end()` and the answer: the bare status
(`quiet`, for a block in the middle of a SAVE or LOAD; `CH_REPLY`, READY
without IDLE, as for `RD_ROPEN`), `SEND_MSG2` (a
listing), or `SEND_MSG`, forced for an error. A `CmdAbort` passes through
to `PROCESS_CMD`.

### `RD_ROPEN(pre, cmd)`

`tpi:ropen name`, PMR1 0 SAVE, 1 LOAD, 2 VERIFY, 3 MERGE: sent by
`SEND_FOPEN` in the middle of the statement, so the answer is the bare
status and there is no mover here. Clears `RD_OPEN`; not ROM 2.5: J; a
build with no RAM disk: `RD_NEEDS_V3`'s message and J; a name
not 1–10 characters or a bad mode: F. Otherwise `RD_OPEN` = [name, mode,
None, False] and 1. A LOAD of a missing name is refused by the first
`tpi:rblk`, the first moment the directory can be read.

`RD_NEEDS_V3`'s refusal is the one answer here with text: `SEND_FOPEN`
reads the answer with `C_END`, which prints a message as it does for
`tpi:fopen`'s ("Not found: …"), and the statement ends there, so no
`tpi:rblk` follows it. Every other answer is `CH_REPLY`'s: READY without
IDLE (F7h). A LOAD or VERIFY
sends its first `tpi:rblk` as soon as it has this answer, and `CH_SEND`
waits only for IDLE before its SYNC; with `SEND_STATUS`'s FFh the SYNC
landed while `PROCESS_CMD`'s tail was draining, which ate it and the first
pre-header bytes behind it ("Partial pre-header 6/10", report 29 from a
program's `VERIFY "r:x" CODE` straight after its SAVE; found in ZEsarUX,
2026-11-19). The tail's IDLE comes once the pre-header capture is armed.

### `RD_HEX(cmd)`

`tpi:rblk`'s eight hex digits as (address, length).

### `RD_RBLK(pre, cmd)`

`tpi:rblk <hex>`, PMR1 0 SAVE, 1 LOAD, 2 VERIFY (a MERGE's blocks are
LOADs), PMR2 the block's flag; one block, by `RD_RUN` with the bare status.
The disk is mounted (no RAM disk: J). Then:

- **SAVE, header** (flag 0, 17 bytes): `save_header` copies it to the board
  and back; it waits in `RD_OPEN`.
- **SAVE, data**: `save_data` under the open name, with the header kept;
  `RD_OPEN` cleared. Write-protect: J; full: Q.
- **LOAD/VERIFY, header**: the file (missing: F); its header copied to the
  2068 from its directory entry (op 2). A second header request in the same
  statement means the ROM skipped the first (the wrong type for the
  statement): R, with the file's type in the log.
- **LOAD/VERIFY, data**: the flag must be the file's (R). Op 2 (LOAD) or op
  3 (VERIFY: R if they differ) for the shorter of the two lengths; lengths
  that differ are R after the copy, as a tape block of the wrong length is.
  `RD_OPEN` cleared.

A missing `RD_OPEN` is F. The ROM clears its TPMODE bit 5 on any status but
1, so a failed block ends the statement; the next `tpi:ropen` resets
`RD_OPEN`.

### `RD_PAYLOAD(cmd)`

The hex after the command word as bytes; bytes 0–1 are the mask, kept in
`RD_MASK`. A bad hex string raises (the caller answers C).

### `RD_RMASK(pre, cmd)`

`tpi:rmask <hex>`: the mask (2 bytes), PMR1 0. Sent by the Megabank ROM
before an `r:` command that has no payload of its own: from `TPI_SEND`
(`MB_TPRE`) when the command text holds `r:`, and from `SET_MODE` for
SAVE/LOAD/VERIFY/MERGE `"r:…"`. A bare status: OK, C for bad hex, or the
`RD_NEEDS_ROM` refusal. No mover: the mask is applied by the command that
follows. On a v2 board the answer is still 1: the ROM reads one status
byte here and sends its command whatever that byte is (`RMASK_SEND`), and
that command's answer is the one that can say why (`RD_NEEDS_V3`).

### `RD_RCHOPEN(pre, cmd)`

`tpi:rchopen <hex>`, PMR1 the stream, PMR2 the record length (FFh for 255
or more). The payload: the mask (2), the 2068 address the block goes to (2),
then the mode (`channels.parse_mode`: `r`, `w`, `a`, `u`, with `b` for
binary; a bad one is Q) and the name, as text with a space between. By
`RD_RUN` with the bare status: a stream over 15 is Q; an empty name or one
with `*` or `?` is a listing (`Disk.open_list` of the names `catalog.match`
picks), which must be mode `r` with no record length (Q); anything else is
`Disk.open_stream`. Then the slot's 15-byte block is copied to the address
(op 2) and the ROM builds its record from it.

### `RD_RCHGROW(pre, cmd)`

`tpi:rchgrow <hex>`, PMR1 the stream. The payload: the mask, the block's
address, the length the stream needs (0 for 65536). `Disk.grow`, then the
block again with the new extent (op 2). Too long or a full disk: Q.

### `RD_RCHCLOSE(pre, cmd)`

`tpi:rchclose <hex>`, PMR1 the stream, the payload the mask. The ROM has
already written the length and position back to the slot; `Disk.close`
puts them in the directory. A refusal (the write-protect switch: J) leaves
the stream open on the 2068.

### `RD_CAT(arg)`

CAT "r:" (anything after the `r:` is Q): mount, `Disk.listing` by
`SEND_MSG2`.

### `RD_CONFIRMED(disk, what)`

Whether a FORMAT, ERASE pattern or restore that loses files has been asked
for twice: true if `disk.confirm` holds the same `what`, at the same
generation, less than `RD_CONFIRM_MS` ago. Either way `confirm` is used up;
when false it is set to this request, and the caller says what it would do
and how to go on. Why not a Y/N prompt: the mover's work comes before the
command's answer, and a prompt (function 86h) *is* the answer, so nothing can
be written after one.

### `RD_ERASE(arg)`

ERASE "r:name": `Disk.erase`. A pattern (`catalog.has_wild`): the matches
(`catalog.match`; none: F), then `RD_CONFIRMED`: the first time a forced
message, "*n* files: *names*. ERASE again to erase them", status 1; the
second, every match's entry cleared and one commit.

### `RD_FORMAT(arg)`

FORMAT "r:[size]": mount without needing a RAM disk; the size by
`ramdisk.parse_size`; write-protect J. Over a RAM disk that holds files,
`RD_CONFIRMED` first ("The RAM disk holds *n* files. FORMAT again to lose
them"); then `Disk.format`.

### `RD_REN(a, b)`

MOVE "r:a" TO "r:b": `Disk.rename`.

### `RD_TAP_READ(path)`

SD active. The first file of a TAP: its first block must be a 19-byte header
block (flag 0), followed by a data block. Returns (header, flag, data), or
`None` for anything else. Reads at most 70 000 bytes, enough for a 64K block.

### `RD_TAP_BYTES(hdr, flag, data)`

A header and a data block as TAP bytes: each block its length, flag, body
and XOR.

### `RD_TAP_WRITE(path, buf)`

SD active. Writes a new file; an existing one, or a missing directory: F.
`REFRESH_IF` its directory.

### `RD_SD_PATH(arg, default)`

SD active. A COPY's card-side name as a real path: resolved from
`TSP.cur_path` (`None` if it leaves the root), `default` appended for a
directory, `.tap` added to a name with no extension.

### `RD_COPY(a, b)`

COPY with an `r:` side.

- **r: to r:**: `Disk.duplicate` (op 6); the same name, or one that exists:
  F.
- **card to r:**: the card first (`SD_CALL`, `RD_TAP_READ`), then the mover
  (`Disk.put`, op 5); the name is `b` after `r:`, or the header's.
- **r: to card**: the mover (`Disk.fetch`, op 4), then the card **between
  operations**, before op 0 (`SD_CALL`, `RD_TAP_WRITE`): after op 0 the Z80
  reads the answer straight away, so nothing slow may come between. The Z80
  waits for READY meanwhile, up to ~19.9 s (`BIOS_WF_NPH`), and `SD_CALL`
  leaves the bus as every SD access does (`ACTIVATE_MQ`: Y = BUSY, TX empty).

### `RD_RAM(pre, cmd)`

`SAVE "tpi:ram"` (or `tpi:ram info`): mount without needing a RAM disk (no
board is not an error here), `Disk.report` by `SEND_MSG2`. `tpi:ram backup
name`: the RAM disk's pages, first to last, each read with op 4 (8K) and
appended to `name.rdi` with its own `SD_CALL`, between operations; a file
that exists: F. Then `REFRESH_IF` for the backup's folder, in an `SD_CALL`
of its own: outside one its `chdir` found no `/sd`, and a backup into the
current folder ended with J. `tpi:ram restore name`: the image's size (a multiple of 8K,
2 pages or more, no bigger than the board) and its superblock (magic and
sum) first; over files, `RD_CONFIRMED`; then each page read from the card
and written with op 5 to the top of this board, the superblock rewritten for
where it now sits (first and last; the generation one more), and the
directory read again. A backup of a 2 MB RAM disk is 256 operations of 8K
at ~85 µs a byte: about three minutes. `tpi:ram alloc` (the spec's open
question 8) is not here: anything else is Q.

## Native SD files: SAVE, LOAD, VERIFY and MERGE "f:path"

The comment at line 4313 and spec [§4a](../../DISK_COMMANDS_SPEC.md)
describe the mechanism. On the ROM, `F_HOOK` (the patched jump at EXROM
01D2h) sees an `f:` name on the calculator stack, makes the statement's
session id (FRAMES+1, never 0) and sends `tpi:fopen <path>` with
`SEND_FOPEN`: PMR1 low = T-ADDR (0 SAVE, 1 LOAD, 2 VERIFY, 3 MERGE), PMR1
high = the token after the name (CODE AFh, SCREEN$ AAh, DATA E4h, LINE
CAh, else 0), PMR2 = the session. An error status raises its report and
the statement ends there. Otherwise `F_HOOK` shortens the name in place —
a SAVE keeps up to 10 characters of the path, a stand-in the Pico ignores;
LOAD, VERIFY and MERGE get `""` — and carries on into the stock SAVE-ETC
body. The next transaction is therefore the ordinary SAVE header block or
LOAD pre-header, carrying the same session id in bytes 3–4. The constants
`NATIVE_TAP`, `MOD_CODE`, `MOD_SCREEN`, `MOD_DATA`, `MOD_LINE` and `KIND`
are in [tspico-state.md](tspico-state.md).

### `NATIVE_OPEN(pre, cmd)`

`tpi:fopen <path>`: checks the name or the file and arms `TSP.native` for
the SAVE or LOAD that follows in the same session.

1. `op, mod, session = par1 & 0xFF, par1 >> 8, par2`; `path` is the text
   after the word. `TSP.native = None`: whatever an earlier statement left
   is dropped. An empty path: `"Name required"`, F.
2. **SAVE (op 0).** `SD_CALL(NATIVE_SAVE_TARGET, path)` gives `(real,
   exists)` or an error (logged, sent). The arm is set: `dict(op=0,
   path=real, session=session, refuse=False)`. If the file exists:
   `SEND_MSG_PROMPT_YN("Replace <base name shortened to 16>? (Y/N)",
   lower=True)` — function 88h, the status 1, the prompt, 00h; the key; for
   any key, `N` included (the ROM reads on after it, #227), its echo (or
   `Y` if unprintable), a CR and 03h. `refuse` becomes true for
   any key but `Y`/`y`. The function returns without another `SEND_MSG`:
   the 88h exchange's status was the command's answer. A new file:
   `SEND_MSG("Saving to <public>", "", 1)`, except for a SCREEN$ (`mod ==
   MOD_SCREEN`), which gets `SEND_STATUS(1)`: the bare status, even with
   VERBOSE on, because a line printed now would be saved in the picture
   (#314).
3. **LOAD, VERIFY, MERGE (op 1–3).** `SD_CALL(NATIVE_LOAD_PREP, path, op,
   mod)` returns the one-shot tape's length or an error (logged, sent). The
   arm is `dict(op=op, session=session, tap=NATIVE_TAP, totlen=res)` and
   the answer `SEND_MSG("Loading <path>", "", 1)`.

Who consumes the arm: `SAVE_TS` ([tspico_io.md](tspico_io.md)) clears
`TSP.native` on entry and uses it only when the SAVE pre-header's session
matches; `refuse` makes it answer the header with `REFUSE_SAVE` → Report
D, because the ROM cannot see the key the Pico read. `LOAD_SERVE` swaps the
one-shot tape in around `LOAD_TS` while the session matches and clears the
arm once the data block is served or the search gives up; a LOAD of
another session drops a stale arm.

Why the lower screen: `SAVE "f:x" SCREEN$` saves the display, and an 86h
prompt on the main screen would be in the picture (spec §4a, PROTOCOL
[§5.4](../../PROTOCOL.md)). The Pico sends function 88h only here. The
prompt is cut to 31 characters so that it and the key echo fit one
lower-screen line. After the key that line is blanked and the ROM's
"Start tape…" is printed over it, so the lower screen never grows to a
third line, which scrolled the picture up one line (#447). `TPI:FOPEN` is in `SD_QUIET`, so a missing card gets
the bare status J; the handler itself answers with `SEND_MSG`, which prints
when VERBOSE is on. That is harmless for the channel reason (SAVE and LOAD
are not inside PRINT # or INPUT #), but not for a SCREEN$ save, whose
picture is the screen: until #314 a new SCREEN$ file was saved with
`Saving to <path>` across its top line when VERBOSE was on. Hence
`SEND_STATUS` for that case. `LOAD "f:x" SCREEN$`'s `Loading <path>` is
left as it is: the picture it loads covers it.

Beware: the arm is set before the prompt, so a BREAK at the prompt
(`CmdAbort` out of `SEND_MSG_PROMPT_YN`) leaves `TSP.native` armed with
`refuse` false; the statement was abandoned on the 2068, so no SAVE of that
session follows, and the next SAVE or LOAD of any other session drops it.

Pinned by `disk_cmds_hosttest.py` (`test_native_open`): a new file arms
`op=0` for the session; a new SCREEN$ file arms it too and answers with
`SEND_STATUS` alone even with VERBOSE on, while another new file still
says `Saving to` (#314); an existing file asks `Replace advent.tap? (Y/N)`
on the lower screen and Y arms to overwrite, N to refuse; a long name is
cut to fit; a directory Q; no such directory, a name FAT can't hold, no
name F, nothing armed; the mounted file Q; a +3DOS program arms a one-shot
tape equal to `native.as_tap(...)`; a raw `.scr` as SCREEN$ is CODE 6912 at
16384; a headerless file as CODE loads whole; a headerless file as a
program F; a program as CODE, MERGE of a screen, SCREEN$ of 300 bytes Q; a
missing file F.

### `NATIVE_SAVE_TARGET(path)`

SD active. The real path and whether it exists, for a SAVE: `None` from
`resolve` or the root itself is `"Not allowed"`, F; a base name that is
empty or holds a character outside `' '`–`'~'` or one of `: * ? \ | " < >`
is `"Name not allowed"`, F; a directory is `"A directory"`, Q; a missing
parent `"Not found: <parent>"`, F; the mounted file `"File is mounted"`,
Q. Returns `((real, file_exists(real)), 1)`. This allowlist is the one
`DISK_NEW_TAP` uses; `SAVE_NAME` in `tspico_io.py` has its own (PROTOCOL
§13, "The two filename allowlists disagree").

### `NATIVE_LOAD_PREP(path, op, mod)`

SD active. Checks the file against the statement and writes the one-shot
tape. Returns `(length of the tape, 1)` or `(message, status)`.

1. The file must exist (F). `size` from `os.stat`; the first
   `native.HDR_LEN` (128) bytes go to `native.describe(head, size)`, which
   gives `(type, length, param1, param2, data offset)` for a +3DOS file or
   a raw 6912-byte screen, else `None`. For `None`: with CODE the whole file
   is taken as `native.headerless_code(size)` (CODE at 32768; the ROM
   loads at the statement's address if one was given, which the Pico
   cannot see); with SCREEN$ `"Not a screen"`, Q; otherwise `"Not a
   TS-Pico file"`, F.
2. What the statement wants: MERGE, or no token, or LINE → a program;
   CODE or SCREEN$ → bytes; DATA → a number or character array. A mismatch
   is `"<name> holds <KIND[type]>"`, Q, before anything loads. SCREEN$ also
   needs `length == native.SCREEN_LEN` (`"Not a screen"`, Q).
3. The tape: `native.tap_block(0x00, native.tape_header(typ,
   native.tape_name(real), length, p1, p2))` is the 21-byte header block.
   The data block is written by hand into `NATIVE_TAP` (`/TMP/native.tap`,
   Pico flash — `LOAD_TS` serves from flash because the card's pins are the
   bus during a LOAD): two length bytes `length + 2`, the flag FFh, then the
   file from `start` in 512-byte chunks with the XOR running from FFh, then
   the XOR byte. A file shorter than its header says: `"Short file"`, status
   2 (R); the tape is left incomplete and nothing is armed.
4. Returns `21 + length + 4`, which becomes `TSP.totlen` while the tape is
   served.

Beware: a +3DOS file whose header length exceeds the file describes as
`None`; loaded as CODE it is taken whole, header included.

## OPEN # channels: tpi:chopen, tpi:chwr, tpi:chrd, tpi:chclose, tpi:chcat

The comment at line 4438 lists the four commands. The ROM's channel driver
([rom/exrom-fdd.md](../rom/exrom-fdd.md)) keeps a 200h-byte record per
stream in CHANS with a 64-byte output buffer and a 255-byte input buffer;
`CH_OUT` buffers what BASIC prints and `CH_FLUSH` sends it as `tpi:chwr
<hex>` when 64 bytes are up, at every CR on a record file and on `v:` and
`x:`, before a fetch and at CLOSE #; `CH_IN` hands out buffered bytes and `CH_FETCH` refills
with `tpi:chrd` (PMR2 = 255). The Pico keeps each stream's path, mode and
position in `CHANNELS` ([tspico-state.md](tspico-state.md)), an instance
of `channels.Channels` over `SD_FS`, and does the text translation there
([channels.md](channels.md)). `CH_STATUS` maps a `ChannelError`'s letter
to a status: `F` 3, `Q` 4, `O` 10 (J); `CH_CALL` applies it and makes any
other letter Q. The card is unmounted between commands, so every operation
on a file opens it, seeks, reads or writes, and closes it — except a binary
stream's reads, which come from an 8K read-ahead window (`CH_AHEAD`, #524)
once a mount has filled it (the comment at 4448–4449). A stream with no
file (`d:`, `v:`, `x:`; `CHANNELS.in_memory`) is written and read with no
card at all.

### `SD_FS`

The file access `channels.Channels` is given on the Pico: five methods
over the SD card, which must be active while they run (`CH_CALL`). The host
test gives `Channels` a dictionary instead (`channels_hosttest.MemFS`), so
nothing in `channels.py` knows about the card.

### `SD_FS.exists(self, p)`

`file_exists(p)` ([tspico-files.md](tspico-files.md)): true for an existing
path that is not a directory.

### `SD_FS.size(self, p)`

`os.stat(p)[6]`, the size in bytes. Raises `OSError` for a missing file.

### `SD_FS.read(self, p, pos, n)`

Opens `p` read-only, seeks to `pos`, returns `f.read(n)`: up to `n` bytes,
fewer at the end of the file.

### `SD_FS.readinto(self, p, pos, buf)`

Opens `p` read-only, seeks to `pos`, `f.readinto(buf)`: fills as much of
`buf` as the file has from `pos`, and returns how many bytes (0 for
`None`). Into the window, not a new `bytes`, so a fill makes no 8K garbage
on the heap. `Channels._fill` calls it, with the card active (`CH_CALL`).

### `SD_FS.write(self, p, pos, data, truncate)`

`truncate` true: `open(p, "wb")` and write `data` — the file is created or
emptied even when `data` is empty (that is how `Channels.open` creates a
file). Otherwise `"ab"` when `pos` is at or past the end (the position is
then implied) and `"r+b"` with a seek to `pos` when it is inside the file:
bytes are overwritten in place and the file never shrinks.
`Channels._put` pads any gap first, so `pos` never exceeds the size.

### `DIR_NAMES(arg)`

The names `OPEN #n,"d:arg"` serves, SD active: what `CAT "arg"` would list,
one per entry, a directory's ending in `/`. `split_arg`, `resolve`, and
`os.stat` as `CATALOG_TEXT`; an unresolvable or missing path raises
`ChannelError("Not found", "F")`; a pattern under a file `("Not a
directory", "F")`; a single file names itself (as typed, not as stored);
a directory gives `catalog.select(os.ilistdir(real), pat)` — the same
order and the same hidden-file rules as CAT (spec §4, stage 3). Called by
`CH_OPEN` inside `CH_CALL`, so the names are read into memory at OPEN and
the stream never touches the card again.

### `CH_OPEN(pre, cmd)`

`tpi:chopen <mode> <path>`: opens stream PMR1 on an `f:` file, a `d:`
listing, the command channel (`x:`) or the v3 card's speech (`v:`). PMR2 is
the record length, 0 for a stream.

1. `stream = PMR1 & 0xFF`; the text splits at its first space into the mode
   and the path (no space: mode `r`, the whole text as the path).
2. **`v:`** (the first two characters, any case; #375), before anything
   touches the card: a board without speech (`board.HAS_SPEECH` false, the
   v2 board) is `CH_REPLY(3)` (F); a record length, or anything after the
   `v:`, is `CH_REPLY(4)` (Q): only `"v:"` itself is speech, so the letter
   stays free for more later. Otherwise `CHANNELS.open_speech(stream,
   board.say)` and `CH_REPLY(1)`. The mode is not checked: OPEN # sends
   `r` when none is given, and the channel is only ever written. No card is
   needed: `SD_NEEDED` lets this command through without one
   (`CH_NOCARD_PATH`).
3. **`x:`** (any case; #404), also before the card: a record length, or
   anything after the `x:`, is `CH_REPLY(4)` (Q). Otherwise
   `CHANNELS.open_command(stream, X_RUN)` and `CH_REPLY(1)`. The mode is not
   checked. No card is needed (`CH_NOCARD_PATH`); `dir` and `info` mount it
   themselves when they run.
4. **`d:`** (the first two characters, any case): the mode must be `r` and
   the record length 0, else `ChannelError("d: is read-only, no record
   length", "Q")`; `CHANNELS.open_list(stream, DIR_NAMES(spec))` inside
   `CH_CALL`. An error is logged at level 1. `CH_REPLY(st)`.
5. **`f:`** (the ROM strips the prefix; the Pico sees the bare path).
   `catalog.resolve(TSP.cur_path, path)`; an empty path, a path above the
   root or the root itself is `CH_REPLY(3)` (F) with no SD access. Then,
   inside `CH_CALL`: a directory is `("A directory", "Q")`; a missing
   parent `("Not found", "F")`; `CHANNELS.open(stream, real, mode, reclen)`
   — which drops any stale entry for the stream, checks the mode and the
   length (Q), requires the file for `r` (F), truncates for `w`, creates
   for `a` and `u`. Errors are logged. `CH_REPLY(st)`.

On the ROM, `CH_OPEN_HOOK` takes `f:`, `d:`, `v:` and `x:` specs (a
`k`/`s`/`p` spec goes to the stock code untouched; `d:`, `v:` and `x:` reach
the Pico whole), reads the optional `,"mode"[,len]`
(`OPEN_SYNTAX` makes the syntax pass store the number's hidden form, which
stock skipped), checks that the record and the command fit (Report 4),
sends the command with the stream in PMR1 and the length in PMR2 (a length
over 255 is sent as 255 so the Pico answers Q), calls `CH_STATUS`, and only
then builds the record and points STRMS at it: an error status from here
raises its report and the 2068 keeps no channel. NEW and a reset orphan the
ROM's records; the Pico's `table.pop` at the next OPEN of the stream makes
that harmless (spec §4, item 5).

Pinned by `disk_cmds_hosttest.py` (`test_channels`): `w` creates; a
missing file for `r` F; a missing directory F; a directory Q; a bad mode Q;
`u` with PMR2 6 is a record file; a length over 254 Q; `d:` lists
directories first with `/`, then files, then end of file; `d:*.bak` and
`d:games/*`; no match opens and reads end of file at once; a missing
directory F; mode `w` or a record length with `d:` Q. The audit test pins
`chopen u` with a record length. `test_speech_channel` pins `v:`: any mode,
either case, no card used; `v:x` and a record length Q; no speech on the
board F. `dirinfo_hosttest.py` pins `x:`: `x:y` and a record length Q;
`X:` opens with no card; `SD_NEEDED` lets `chwr` and `chrd` on it through
with no card.

### `SCREEN_LINES(text)`

A generator: the lines a listing's text makes on the 2068's 32-column
screen, with no colors, for `CH_CAT`. The text is what `SEND_MSG2` would
get before any coloring: 32-character rows that wrap, CRs, and control
codes. INK to OVER (16–21) are dropped with their one parameter, AT and TAB
(22, 23) with their two, any other code below 32 alone. A row that reaches
32 characters ends a line; a CR straight after it ends nothing (`full`), as
on the screen, so a listing of full rows each with a CR doesn't get a blank
line between rows. Each line comes with its trailing spaces cut; what is
left at the end is the last line. It reads the text with `len()` and `[i]`
only, so a `DirText` (`lista`) makes one row at a time and the listing is
never joined (rule 6 in [the memory appendix](../appendix/memory.md)).
Pinned by `dirinfo_hosttest.py`: wrapping, the CR after a full row, the
codes and their parameters dropped.

### `CH_CAT(pre, cmd)`

`tpi:chcat [x]`: `CAT #n` and `CAT #n;"x"` (#404). The listing `CAT` or
`CAT "x"` would show is written as plain lines into the file open on
stream PMR1, at its position, instead of to the screen. The ROM can't do it
itself: printing a reply into an `f:` stream mid-transaction would need the
stream's flush, whose SYNC ends the reply ([rom/exrom-fdd.md](../rom/exrom-fdd.md#cat_hash-3932h)).
It has already checked the stream (Report O) and sent what was printed to
it first.

`stream = PMR1 & 0xFF`; PMR2 nonzero means a string came, the argument
being the text after the word (`getArgs`, stripped). Inside `CH_CALL`:

1. The stream must be open (`ChannelError` `O`, which `CH_STATUS` makes
   J: the ROM checked it already, so only a Pico out of step with the ROM
   gets here) and a file opened to be written: `d:`, `v:`, `x:`
   (`in_memory`) or mode `r` is Q.
2. The text: no string, `LISTING_FRESHEN()` then `lista`, the folder
   listing `CAT` shows; `""`, Q, nothing written (`CAT ""` is a menu, which
   can't go into a file, #444); `">"`, `TAPDIR_TEXT(0, 0)`, every block of the
   mounted TAP or the nothing-mounted notice ([tspico-commands.md](tspico-commands.md#tapdir_textpar1-par2));
   anything else, `CATALOG_TEXT(x)`, whose refusal (not found, a bad
   pattern) is its message with `F`.
3. `CHANNELS.write_text(stream, SCREEN_LINES(text))`
   ([channels.md](channels.md#channelswrite_textself-stream-lines)): a
   text file gets LF line ends, a binary one CRs, a record file a record a
   line (Q for one too long).

A failure is logged at 1 (`CAT #n: message`), and the answer is
`CH_REPLY(st)`, a bare status: `TPI:CHCAT` is in `SD_QUIET`, so no card is
J without a message. The card is needed for every form (`CH_CALL`), even
`CAT #n;">"`, because the file is on it. Nothing in the listing is
colored or keyword-expanded, and there is no `Scroll?` pager.

Pinned by `dirinfo_hosttest.py` (the bare form is `lista`'s lines after
what was printed, `"*.tap"` appends `CATALOG_TEXT`'s rows, `"nothere"` is F
and writes nothing, `""` Q and writes nothing, `">"` the notice; a closed stream J; mode `r`, `x:` and
`d:` Q) and `channels_hosttest.py` (`write_text`). The emulator (the real
ROM and firmware) ran every form and read the file back with `INPUT #`.
Not yet on hardware.

### `CH_NOCARD_PATH(cmd)`

Is this `tpi:chopen` text for a channel with no file: the speech channel or
the command channel? The path (the text after the mode, or all of it)
starts with `v:` or `x:` in either case. `SD_NEEDED` asks it so `OPEN
#n,"v:"` and `OPEN #n,"x:"` work with no card in; `CH_OPEN` then answers
them, and `v:anything` or `x:anything` (Q), without the card too. Pure: it
reads only `cmd`. `CH_SPEECH_PATH` (#375) until #404 added `x:`.

### `X_RUN(line)`

The answer to one line printed to `OPEN #n,"x:"` (#404), for `INPUT #` to
read one value a line: plain text for a program, not laid out for the
screen. `Channels._command` calls it with the line stripped; the word is
matched in either case:

| Command | Answer |
|---|---|
| `path` | the current folder, `public_path()`, as `tpi:path` shows it |
| `dir` | `XDirText(INDEX)` ([tspico-files.md](tspico-files.md)): the folder count, the file count, then `dirinfo.tap`'s rows, made as they are read |
| `mount` | the mounted file, `public_fname()`, or an empty line when none is |
| `info` | five lines: the card's label, its free bytes and its total bytes (`os.statvfs`), `TSP.FW_VERSION`, and the ROM's version from `rom_id` (`"2.5"`; empty when the ROM sent FFh) |

`path` and `mount` read only RAM. `info` mounts the card for
`os.statvfs("/sd")` (`ACTIVATE_SD` … `DEACTIVATE_SD`, `ACTIVATE_MQ` in a
`finally`). It names `/sd` because `ACTIVATE_SD` doesn't change folder: the
unmount at the end of the last command left the current folder at `/`, so
`statvfs("")` measured the Pico's flash (until 2026-11-10 it did, and
`info` gave 1.4 MB). With no
card, or an SD error, the label is empty and both sizes 0, and the versions
are still there. `dir` mounts the card for `LISTING_FRESHEN`, so the index
matches the card before its rows are read, then collects garbage before it
makes the `XDirText`; an `OSError` is `ChannelError("No card", "O")` (J)
when the card is missing, `("SD card error", "F")` otherwise. Anything else
is `("Not an x: command", "Q")`.

It runs inside `tpi:chwr`, one of `SD_QUIET`'s commands, so it never
prints: the answer waits in the channel for the next `INPUT #`. Pinned by
`dirinfo_hosttest.py`: `dir`'s counts and rows are those of a fresh
`dirinfo.tap` for the folder as it is now, read to the end in 255-byte
reads, then end of file; `path` after a `dir` read only in part is just
the path; `mount` with a file and with none; `info` with a card and
without; `dir` with no card J; an unknown command Q and nothing to read.
The emulator (`tools/emu`, the real ROM and firmware) ran the same: the
four commands, `TO` slices of the rows, end of file as Report 8, `path`
and `dir` after a `MOVE TO`.

### `CH_WRITE(pre, cmd)`

`tpi:chwr <hex>`: what BASIC printed to stream PMR1, as hexadecimal pairs
in the command text (the body must be text, and 9 + 128 characters stay
under the 256-byte command). The pairs are decoded with `int(.., 16)`; a
bad digit is `CH_REPLY(5)` (C) and nothing is written.
A stream with no file (`CHANNELS.in_memory(stream)`: `v:`, `x:`, `d:`)
skips the card: `CHANNELS.write` runs directly. On speech each whole line
is handed to `board.say` as it arrives; on `x:` each whole line runs as a
command (`X_RUN`, which mounts the card itself for `dir` and `info`); on
`d:` the bytes are dropped. A `ChannelError` (an unknown `[NAME]`, an
unknown command) becomes its report (Q; `dir` with no card J), an
`OSError` (speech never started at boot) is logged at level 1 and
answered J. `SD_NEEDED` let the command through without a card for the
same reason. Otherwise:
`CH_CALL(CHANNELS.write, stream, data)` mounts the card, stores the bytes
at the stream's position with the TAB escape (23, lo, hi) honored and
text translated, and gives the card back; a stream that is not open is
`O` → J, `TAB 0` followed by data or a record overrun `Q`.
`CH_REPLY(st)`. Output to a read stream is accepted and dropped — INPUT #'s
prompt items. The ROM's `CH_FLUSH` zeroes its count before sending, so
bytes the Pico refuses are dropped with the report and CLOSE # can still
close the stream. Pinned by `test_channels`: two writes translated and
appended; bad hex C; binary bytes as sent; `TAB 2` into record 2, padded.
`test_speech_channel`: a line said at its CR, nothing before it, J with
speech off, no card used.

### `CH_READ(pre, cmd)`

`tpi:chrd`: up to PMR2 bytes from stream PMR1, as a data phase read blind
by the ROM. `n = max(1, min(255, PMR2 or 255))`.

1. A stream with no file (`CHANNELS.in_memory(stream)`: a `d:` listing or
   an `x:` answer, both in RAM) is read by `CHANNELS.read` directly, with
   no mount; a `ChannelError` becomes its status through `CH_STATUS`.
   Since #404; before it, a `d:` read went through `CH_CALL` and mounted
   the card for every 255 bytes. Otherwise `CHANNELS.read_ahead(stream, n)`
   first (#524): a binary stream's next bytes may be in the read-ahead
   window from an earlier fill ([channels.md](channels.md#channelsread_aheadself-stream-n)),
   and then there is no mount. Before it is used, `board.card_present()`
   is asked ([board.md](board.md)): `False`, a card pulled since the fill
   on the v3 card, drops the window and goes to the card, which then says
   no card; v2 has no switch (`None`), and neither does a v3 expander that
   doesn't answer. None from `read_ahead` (a miss, a text or record
   stream): `CH_CALL(CHANNELS.read, stream, n)`, whose mount drops the old
   window and whose read fills a new one. Any path gives the bytes (`b""`
   at the end of the file) or an error status. Before #524 every 255 bytes
   of a file cost a mount and a card start-up: a 29 619-byte JPEG took 118
   (the issue measured about 458 bytes/s end to end); now 4. The cost of a
   hit was not measured on hardware when this was written (the gain was
   counted in mounts by the host test, not timed).
2. An error, or no bytes: one byte — the status, or 7 (`_7_8_EOF`) for the
   end of the file — then `CH_READY()`. Return.
3. `gc.collect()` first, so no collection pauses the stream. `x` is the XOR
   of the bytes.
4. With DMA, or the v3 card's queue (`tspico_io.CAN_STREAM()`): the whole reply, `1`, the count, the bytes
   and `x`, is one buffer for `STREAM_DMA(MQ, out, _CMD_ECHO, CMD_STALL_MS,
   CH_READY)` ([tspico_io.md](tspico_io.md)): the channel feeds the TX FIFO
   from hardware and calls `CH_READY` once it is running. A port-0Fh write
   (BREAK, SYNC) or a stall returns a reason, raised as `CmdAbort` for
   `PROCESS_CMD`. `None` means no DMA: fall through.
5. By hand: `CMD_PUT(1)`, `CMD_PUT(count)`, `CH_READY()` — data in TX before
   READY — then each byte and `x`, each `CMD_PUT` waiting for room.

The ROM (`CH_FETCH`) waits READY after the body, reads the status, and for
1 reads the count, then each byte after a 16-iteration delay loop, then the
XOR; a mismatch is Report R ("a starved FIFO"); 7 makes `CH_IN` return NC
NZ, which the ROM's WAIT-KEY turns into Report 8; any other status is
`status − 1` to `STATUS_REPORT`. It reads with no handshake per byte, so
the Pico must never pause longer than the four-deep FIFO covers: the
comment here says ~70 µs a byte and ~280 µs of slack; `fddcmd.asm`,
PROTOCOL [§7](../../PROTOCOL.md) and ROM_CHANGES.md say ~75 µs
*(unverified: the figure is the 2068's loop timing, and the two numbers in
the sources differ)*. The count is one byte, so a reply is at most 255
bytes; `Channels.read` never returns more than asked.

Pinned by `test_channels`: `chrd 6` gives `1, 6, READY, the bytes, XOR`;
then the rest, then `7, READY`; a stream that is not open gives its status
alone. `test_channels` also pins that no handler calls `MQ_READY`
(READY + IDLE) here.

### `CH_CLOSE(pre, cmd)`

`tpi:chclose`: closes stream PMR1. Closing a stream that is not open is
status 1. `CHANNELS.close_writes(stream)` asks whether closing will write —
only a record file with a record left open by a trailing `;` (`PRINT
#4;TAB n;"ab";`), which `Channels.close` pads to its full length on the
card. If not: `CHANNELS.close(stream)` without the card, `CH_REPLY(1)`. If
so: `CH_CALL(CHANNELS.close, stream)`, which mounts the card; an error
(no card: J; an SD error: F) is logged and sent, and the stream stays in
`CHANNELS`.
A speech stream (`v:`) and a command stream (`x:`) never write to the
card, so they take the first path: `Channels.close` drops the entry (on
speech, after saying what is left of an unfinished line, even when speech
is off).

The long comment at line 4818 is the history. When channels arrived (#83)
`close()` only dropped the entry, so `CH_CLOSE` never activated the card
and `TPI:CHCLOSE` went into `SD_FREE`. Records (#84) made `close()` write
the padding, onto a card that was not mounted: an `OSError`, Report J and a
short record, found by the [2026-09-30 audit](../../AUDIT-2026-09-30.md)
(§1 item 3). `TPI:CHCLOSE` stays in `SD_FREE` on purpose: CLOSE # of a
read stream, or of a write stream with nothing pending, must work with no
card in, so the dispatcher must not refuse it up front. Keeping the stream
open on an error is deliberate too: the ROM's `CH_CLOSE_HOOK` flushes,
sends `tpi:chclose`, and calls `CH_STATUS`, which raises the report before
the record is reclaimed, so BASIC still has the stream and CLOSE # can be
repeated once the card is back, writing the padding then.

Pinned by `src/test/audit_fixes_hosttest.py` (`test_ch_close`): an open
record is padded with the card active and nothing touches the card while it
is inactive; a read stream closes with no card; an open record with no card
answers J and the stream stays open; with the card back the same CLOSE #
pads and closes. `disk_cmds_hosttest.py`: `chclose` of a stream that is
not open is status 1.
