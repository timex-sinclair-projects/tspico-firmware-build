# TS/tspico.py (part 6) — the `tpi:` commands

Source: [`src/TS/tspico.py`](../../../src/TS/tspico.py): the handlers at
2899–2983 (`DIR`), 4841–5203 (`IDIR` … `SA_NOT_IMP`), 5268–5535
(`APPEND`, `BLKRCV`), 5627–6290 (`CDIR` … `GETLOG`), 6425–6869
(`LOGLEVEL` … `MEMDOCK`), 6872–6980 (`MODEM` … `GREET`), 6983–7264 (`WIFI` … `NET_UPDATE`), 7326–7402 (`REW`), 7565–7839 (`BAD_CODE` …
`NOP`) and 7952–8052 (the printer settings); the dispatch table
`SA_funct` at 8503–8567, inside `TS2068_IO`.

`SAVE "tpi:word args" CODE a,b` sends the text `tpi:word args` and the two
numbers to the Pico; `PROCESS_CMD` looks the word up in `SA_funct` and
calls the handler. This chapter is that table, one row per word, and then
every handler of this part of the file in source order: what each form of
the command does, what it answers, which reports it gives and why, what
it needs from the bus and the SD card, and what state it changes. The
handlers of the ROM's disk keywords and channels (`DISK_*`,
`NATIVE_OPEN`, `CH_*`) are in [tspico-disk.md](tspico-disk.md); mounting
(`LOAD "tpi:name"`, `MOUNT_FILE`, `LOAD_TPI`) and the helpers the handlers
share (`getArgs`, `PARAMS`, `ChangeDir`, `getBoot`, `getDock`,
`SYSTEM_SLOT_LOCK`, `BOOT_SLOT_CLASH`, `FORGET_MOUNT`, `ResolveIndexName`) in
[tspico-files.md](tspico-files.md); external commands in
[extcmd.md](extcmd.md). For the user's view of each command see the
[user manual, chapter 10](../../manual/user-manual.md#103-the-tpi-commands);
where the manual and the code differ, the entries below say so.

## Map

| Symbol | Line | Command(s) |
|---|---|---|
| `DIR(pre, cmd)` | 2899 | `tpi:dir` |
| `IDIR(pre, cmd)` | 4841 | `tpi:idir` |
| `PATH(pre, cmd)` | 5072 | `tpi:path` |
| `TAPDIR(pre, cmd)` | 5104 | `tpi:tapdir` |
| `TAPDIR_TEXT(par1, par2)` | 5129 | `TAPDIR`'s text; `tpi:chcat` (`CAT #n;">"`) |
| `SA_NOT_IMP(pre, cmd)` | 5200 | the five reserved words |
| `APPEND(pre, cmd)` | 5268 | `tpi:append` |
| `BLKRCV(pre, cmd)` | 5333 | `tpi:blkrcv` |
| `CDIR(pre, cmd)` | 5627 | `tpi:cd` |
| `FWD(pre, cmd)` | 5693 | `tpi:ffw` |
| `GETHELP(pre, cmd)` | 5788 | `tpi:help` |
| `GETINFO(pre, cmd)` | 6001 | `tpi:info` |
| `MEM_STEP` | 6091 | `LARGEST_BLOCK`'s precision |
| `LARGEST_BLOCK()` | 6094 | `tpi:meminfo`'s largest block |
| `MEMINFO(pre, cmd)` | 6118 | `tpi:meminfo` |
| `GETLOG(pre, cmd)` | 6163 | `tpi:log` |
| `LOGLEVEL(pre, cmd)` | 6425 | `tpi:loglevel` |
| `MDIR(pre, cmd)` | 6484 | `tpi:md` |
| `MEMBOOT(pre, cmd)` | 6606 | `tpi:boot`, `tpi:memboot` |
| `DOCK_CART_MSG` | 6729 | what `ZX48` and `BLKRCV` say in cartridge dock mode |
| `SET_DOCK_CART(on)` | 6732 | cartridge dock mode on or off, kept in `config.ini` |
| `MEMDOCK(pre, cmd)` | 6751 | `tpi:dock`, `tpi:memdock` |
| `MODEM(pre, cmd)` | 6872 | `tpi:modem` |
| `SAY(pre, cmd)` | 6914 | `tpi:say` |
| `GREET(pre, cmd)` | 6944 | `tpi:greet` |
| `WIFI_HINT` | 6983 | how to join, in `WIFI`'s and `NET`'s answers |
| `WIFI(pre, cmd)` | 6986 | `tpi:wifi` |
| `NET(pre, cmd)` | 7024 | `tpi:net` |
| `NET_SHOW(net, title, rows, foot)` | 7084 | `tpi:net`'s numbered list |
| `NET_LIST(net, folder, part)` | 7095 | a folder's index part, fetched and listed |
| `NET_OPEN(net, k, par1)` | 7108 | `tpi:net <number>` |
| `NET_GET(net, e, par1)` | 7125 | a tape downloaded to `/TAP/NET` |
| `NET_EXISTS(dest)` | 7159 | is it on the card, before the fetch |
| `NET_WRITE(dest, buf, n)` | 7164 | a download's buffer to a file on the card |
| `NET_FETCH_FULL(net)` | 7182 | the full index, fetched |
| `NET_INFLATE(net, n)` | 7188 | the full index, gunzipped onto the card |
| `NET_FIND_MS` | 7218 | how long a first `find` may spend on the index and still search |
| `NET_FIND(net, words)` | 7221 | `tpi:net find` |
| `NET_SEARCH(net, words)` | 7255 | `NET_FIND`'s search, with the card |
| `NET_UPDATE(net)` | 7261 | `tpi:net update` |
| `AUTOMOUNT(pre, cmd)` | 7267 | `tpi:automount` |
| `REW(pre, cmd)` | 7326 | `tpi:rew` |
| `BAD_CODE(command, par1, par2)` | 7565 | the "Bad CODE" message |
| `BAD_ARG(command, arg)` | 7570 | the "Bad argument" message |
| `RM(pre, cmd)` | 7575 | `tpi:rm` |
| `RM_CHECK(name)` | 7621 | `RM`'s checks, with the card |
| `UNMOUNT(pre, cmd)` | 7642 | `tpi:close` |
| `VERB_TOGGLE(pre, cmd)` | 7702 | `tpi:verbose` |
| `ZX48(pre, cmd)` | 7756 | `tpi:zx48` |
| `NOP(pre, cmd)` | 7822 | `tpi:nop` |
| `PRN_OPEN(pre, cmd)` | 7952 | `tpi:opprint` |
| `PRN_CLOSE(pre, cmd)` | 7973 | `tpi:clprint` |
| `PRN_FLAG(pre, cmd)` | 7984 | `tpi:autolf`, `tpi:noautolf`, `tpi:autopg`, `tpi:noautopg` |
| `PRN_STYLE(pre, cmd)` | 7997 | `tpi:prnstyle` |
| `PRN_SIZE(pre, cmd)` | 8016 | `tpi:prnsz` |
| `PRN_BMP(pre, cmd)` | 8039 | `tpi:bmp` |

Between these, in the same stretch of the file, are functions other
chapters own: `ListMenu` ([tspico-messages.md](tspico-messages.md)),
`isTapMounted`, `dir_exists`, `file_exists`, `public_path`,
`public_fname`, `ChangeDir`, `getArgs`, `LOAD_CONFIG`, `getBoot`,
`getDock`, `SYSTEM_SLOT_LOCK`, `BOOT_SLOT_CLASH`, `REMOVE_DIR`, `ResolveIndexName`,
`LOAD_TPI`, `FORGET_MOUNT` ([tspico-files.md](tspico-files.md),
[tspico-dispatch.md](tspico-dispatch.md)), `xchr`, `xstr`, `BUILD_FIT`,
`SEND_MSG_PROMPT_YN` ([tspico-messages.md](tspico-messages.md)).

## How a handler is called

`PROCESS_CMD` ([tspico-dispatch.md](tspico-dispatch.md)) has read the
pre-header and the body, checked the body's XOR, and decoded the text.
Then:

1. `cmd = "D.." + text`. The three characters stand for the body's `'D'`
   and length bytes, so `cmd[3:]` is the text (`tpi:dir *.tap`) and
   `cmd[7:]` the text after `tpi:`. Handlers take their argument with
   `getArgs`, the text after the first space past `cmd[7:]`.
2. The command word is the text up to its first space, upper-cased, with
   `TPI:`: `"TPI:DIR"`. The keys of `SA_funct` are such words, with no
   trailing space, as the comment above it (8500–8501) says (until #181 it
   said commands taking a name needed one).
3. **The card gate.** If the command needs the card (`SD_NEEDED`: every
   word of `SA_funct` not in `SD_FREE` but `tpi:dir >`, `tpi:chopen` of `v:` or `x:`, `tpi:chwr` and `tpi:chrd` on a stream with no file, and `tpi:help` with a topic) and
   `TSP.sd_present` is false, the card is probed once (`SD_PROBE`); still
   none, and `NO_CARD_REPLY` answers ("No SD card…", Report J) without
   calling the handler ([tspico-bus.md](tspico-bus.md#sd_neededload_cmd-cmd_word-cmd_exec-sa_funct-streamnone)).
   A card believed present is not probed: the handler's own mount finds
   out.
4. `SA_funct[word](pre, cmd)`. External commands (`EXT_SA_FUNCT`) are
   called as `f(MQ, TSP, pre, cmd)` instead. An unknown word gets "Unrecognized
   command: TPI:WORD" and `SAVE "tpi:help" for info`, Report C.

What a handler gets:

- **`pre`**, the ten pre-header bytes. `PARAMS(pre)` gives the `CODE`
  numbers `(par1, par2)`, each 16-bit; without `CODE` both are 0, which is
  why "no CODE" and `CODE 0,0` are the same command everywhere. Handlers
  that chain to another handler build a fresh `pre = [0] * 10` and set
  `pre[3]` (par1's low byte) and `pre[5]` (par2's low byte).
- **`cmd`**, as above. `getArgs(cmd)` is the text after the first space
  following the word, case kept, not stripped.

What a handler must do:

- **Answer exactly once**, with one of the builders of
  [tspico-messages.md](tspico-messages.md): `SEND_MSG` (a bare status
  unless VERBOSE is on or the message is forced), `SEND_MSG2` (pages),
  `ListMenu`, `SEND_MSG_PROMPT_YN`, `PROMPT_EACH` — or, for the few that
  answer by hand (`NOP`, `BLKRCV`), one status byte and `MQ_READY()`. After
  a builder that waits for keys the exchange is over; nothing more may be
  sent. A handler that answers nothing leaves the ROM to read the tail's
  pre-load `01h` as its status: "0 OK".
- **Give the bus back** after any SD access: `SD_CALL`, or
  `ACTIVATE_SD` … `DEACTIVATE_SD`, `ACTIVATE_MQ` before answering
  ([tspico-bus.md](tspico-bus.md)). Several of the older handlers here
  (`GETHELP`, `MDIR`) call `ACTIVATE_SD` with no `try`: if it raises, the
  exception reaches `PROCESS_CMD`, and `FAIL_CMD` gives the bus back and
  answers Report J.
- **Let `CmdAbort` through.** Never catch `BaseException` or use a bare
  `except:` around an answer builder ([tspico-bus.md](tspico-bus.md#cmdabort)).
- **Not stage the pre-load.** `PROCESS_CMD`'s tail does that.

Status conventions in these handlers: a bad `CODE` or a bad word argument
is Report A (`_8_A_Invalid_arg`) with `BAD_CODE`'s or `BAD_ARG`'s message;
a name that is missing or not allowed is F; a request that cannot be
carried out (the mounted file, a full flash) is Q. "Shown" below means
the message is forced (`SEND_MSG(…, True)`) and appears whatever VERBOSE
says; otherwise only the report is seen with VERBOSE off. The reports
themselves are in [tspico-state.md](tspico-state.md#the-status-codes).

## The dispatch table, `SA_funct`

Built in `TS2068_IO` (8503) as a literal dictionary; `PROCESS_CMD`
receives it as an argument. 52 words, 32 handlers here and 9 in
[tspico-disk.md](tspico-disk.md). "Card" says whether the card gate
applies (the word is not in `SD_FREE`).

| Word | Handler | Card | Forms | Answer |
|---|---|---|---|---|
| `tpi:append` | APPEND | no | no `CODE`: show; `CODE 1,1` or `on`: on; `CODE 1,0` or `off`: off | `SEND_MSG`; the show form shown |
| `tpi:blkrcv` | BLKRCV | no | `CODE len,offset`; sent by the ROM/DCK updater loaders | one status, then a blind byte stream |
| `tpi:cd` | CDIR | yes | `tpi:cd name` (`..`, `/`, `-`, paths); `CODE 1,0`/`1,1`/`1,2`/`2,0` to list, pick, list in full, show; no name: a menu (`CODE 0,1`: of every folder) | `SEND_MSG`, a listing, or `ListMenu` |
| `tpi:close` | UNMOUNT | no | — | `SEND_MSG`, always 0 OK |
| `tpi:dir` | DIR | yes (not with `r:` names or `>`: [tspico-disk.md](tspico-disk.md#rd_onlycmd_word-cmd_exec)) | no `CODE`: the listing; `tpi:dir arg`: CAT `arg`; `tpi:dir >`: CAT `">"`, the mounted TAP; `CODE 1,n`: file `n`'s full name; `CODE 2,n`: full names from `n` | `SEND_MSG2`, or `SEND_MSG` |
| `tpi:copy` | DISK_COPY ([tspico-disk.md](tspico-disk.md#disk_copypre-cmd)) | yes (not with `r:` names: [tspico-disk.md](tspico-disk.md#rd_onlycmd_word-cmd_exec)) | `a\|b` from COPY, or `a b` by hand | `SEND_MSG`, or `SEND_MSG2` for a pattern |
| `tpi:erase` | DISK_ERASE ([tspico-disk.md](tspico-disk.md#disk_erasepre-cmd)) | yes (not with `r:` names: [tspico-disk.md](tspico-disk.md#rd_onlycmd_word-cmd_exec)) | a name or a pattern | `SEND_MSG`, or `PROMPT_EACH` |
| `tpi:format` | DISK_FORMAT ([tspico-disk.md](tspico-disk.md#disk_formatpre-cmd)) | yes (not with `r:` names: [tspico-disk.md](tspico-disk.md#rd_onlycmd_word-cmd_exec)) | `x.tap`, `dir/`, or `:name` (the label) | `SEND_MSG` |
| `tpi:ren` | DISK_REN ([tspico-disk.md](tspico-disk.md#disk_renpre-cmd)) | yes (not with `r:` names: [tspico-disk.md](tspico-disk.md#rd_onlycmd_word-cmd_exec)) | `old\|new` from MOVE, or `old new` by hand | `SEND_MSG` |
| `tpi:label` | DISK_LABEL ([tspico-disk.md](tspico-disk.md#disk_labelpre-cmd)) | yes | none: show; a name; `-`: take it off | `SEND_MSG`; the show form shown |
| `tpi:fopen` | NATIVE_OPEN ([tspico-disk.md](tspico-disk.md#native_openpre-cmd)) | yes | sent by the ROM before `SAVE`/`LOAD "f:…"` | `SEND_MSG`, or the `88h` prompt |
| `tpi:chopen` | CH_OPEN ([tspico-disk.md](tspico-disk.md#ch_openpre-cmd)) | yes; not for `v:` or `x:` | sent by the ROM's `OPEN #` | `CH_REPLY` |
| `tpi:chwr` | CH_WRITE ([tspico-disk.md](tspico-disk.md#ch_writepre-cmd)) | yes; not to a `d:`, `v:` or `x:` stream | sent by `PRINT #` | `CH_REPLY` |
| `tpi:chrd` | CH_READ ([tspico-disk.md](tspico-disk.md#ch_readpre-cmd)) | yes; not from a `d:` or `x:` stream | sent by `INPUT #`, `INKEY$ #` | a data phase |
| `tpi:chclose` | CH_CLOSE ([tspico-disk.md](tspico-disk.md#ch_closepre-cmd)) | no | sent by `CLOSE #` | `CH_REPLY` |
| `tpi:chcat` | CH_CAT ([tspico-disk.md](tspico-disk.md#ch_catpre-cmd)) | yes | sent by `CAT #n` (none) and `CAT #n;"x"` (`x`; PMR2 = 1) | `CH_REPLY`; the listing goes into the file |
| `tpi:ffw` | FWD | no | `CODE 0,n` blocks, `1,n` blocks and list, `2,n` files, `3,n` files and list | `SEND_MSG`, or `TAPDIR`'s listing |
| `tpi:help` | GETHELP | a topic: yes | no argument: the summary; `?`: the topics; a topic; a topic with `CODE 0,1`: message but don't error if not found, with `CODE 0,2`: no message and no error if not found | `SEND_MSG2` |
| `tpi:idir` | IDIR | yes | —; sent by `CAT ""` (#444) | `ListMenu` |
| `tpi:info` | GETINFO | no | — | `SEND_MSG2` |
| `tpi:log` | GETLOG | no | `CODE 0,n`: the last `n` bytes; `clear` (asks), `clear` `CODE 255,0` | `SEND_MSG2`, `SEND_MSG`, or the Y/N prompt |
| `tpi:loglevel` | LOGLEVEL | no | no `CODE`: show; `CODE 1,n` or `tpi:loglevel n` | `SEND_MSG`; the show form shown |
| `tpi:md` | MDIR | yes | `tpi:md name`; `CODE 1,0` to go into it | `SEND_MSG`, or `CDIR`'s |
| `tpi:boot` | MEMBOOT | no | no `CODE`: show; `CODE mem,slot` | `SEND_MSG`; the show form shown |
| `tpi:memboot` | MEMBOOT | no | the same | the same |
| `tpi:dock` | MEMDOCK | no | no `CODE`: show; `CODE 0,1`: the previous; `CODE 0,2`: swap; `CODE 0,3`: the cartridge slot; `CODE mem,slot` | `SEND_MSG` |
| `tpi:memdock` | MEMDOCK | no | the same | the same |
| `tpi:modem` | MODEM | no | none: show; `tpi:modem 2050`, `hayes` or `off`; `flow on`, `flow off` | `SEND_MSG`; the show form shown |
| `tpi:say` | SAY | no | text, `[allophones]`, or nothing (stop) | `SEND_MSG` (not shown, unless an error) |
| `tpi:greet` | GREET | no | none: show; text, or `off` | `SEND_MSG`; the show form shown |
| `tpi:wifi` | WIFI | no | none: show; `name,password` | `SEND_MSG`, shown |
| `tpi:net` | NET | yes | none: the categories; a number; `more`; `..`; `find word…`; `update`; `CODE 255,0`: replace without asking | `SEND_MSG2` (a list), `SEND_MSG`, or the Y/N prompt |
| `tpi:automount` | AUTOMOUNT | no (looks itself) | none: show; a `.tap` name or path, or `off` | `SEND_MSG`; the show form shown |
| `tpi:nop` | NOP | no | — | `01h` |
| `tpi:path` | PATH | no | no `CODE`: the folder; `CODE 1,0`: the mounted file | `SEND_MSG`, shown |
| `tpi:rew` | REW | no | as `tpi:ffw`, backwards | as `tpi:ffw` |
| `tpi:rm` | RM | yes | a name, a path or an index; `CODE 255,0`: no question | the Y/N prompt, or `SEND_MSG` |
| `tpi:tapdir` | TAPDIR | no | `CODE 0,n` blocks, `1,n` files, `n` either side of the pointer; `n = 255` a screenful | `SEND_MSG2` |
| `tpi:verbose` | VERB_TOGGLE | no | no `CODE`: show; `CODE 1,n` or `on`/`off` | `SEND_MSG`; the show form shown |
| `tpi:zx48` | ZX48 | no | `CODE a,b`: `a` 1 = no message; `b` 1 normal loader, 2+ compatible, ≥ 16384 its buffer | `SEND_MSG`, then ZX48 mode |
| `tpi:autolf` | PRN_FLAG | no | — | `SEND_MSG` |
| `tpi:autopg` | PRN_FLAG | no | — | `SEND_MSG` |
| `tpi:bmp` | PRN_BMP | no | `CODE width,height` | `SEND_MSG` |
| `tpi:clprint` | PRN_CLOSE | yes | — | `SEND_MSG` |
| `tpi:config` | SA_NOT_IMP | no | reserved | Report C |
| `tpi:delete` | SA_NOT_IMP | no | reserved | Report C |
| `tpi:freset` | SA_NOT_IMP | no | reserved | Report C |
| `tpi:getconfig` | SA_NOT_IMP | no | reserved | Report C |
| `tpi:list` | DISK_LIST ([tspico-disk.md](tspico-disk.md#disk_listpre-cmd)) | yes | a file name, from `LIST x$` | `SEND_MSG2`, or `SEND_MSG` for an error |
| `tpi:meminfo` | MEMINFO | no | a tag; `map` adds the heap map (console only) | `SEND_MSG`, shown; the MEM line on the console |
| `tpi:noautolf` | PRN_FLAG | no | — | `SEND_MSG` |
| `tpi:noautopg` | PRN_FLAG | no | — | `SEND_MSG` |
| `tpi:opprint` | PRN_OPEN | yes | — | `SEND_MSG` |
| `tpi:prnstyle` | PRN_STYLE | no | `zmakebas`, `plain`, or none to show it | `SEND_MSG` |
| `tpi:prnsz` | PRN_SIZE | no | `CODE cols,lines`, or `tpi:prnsz cols lines` | `SEND_MSG` |
| `tpi:ram` | RD_RAM ([tspico-disk.md](tspico-disk.md#rd_rampre-cmd)) | only `backup`/`restore` | none or `info`: the Megabank board and its RAM disk; `backup name`, `restore name`: the RAM disk as `name.rdi` on the card. Megabank ROM (2.5) only | 89h (the mover), then `SEND_MSG2` or `SEND_MSG` |
| `tpi:rblk` | RD_RBLK ([tspico-disk.md](tspico-disk.md#rd_rblkpre-cmd)) | no | sent by the Megabank ROM for each block of `SAVE`/`LOAD`/`VERIFY`/`MERGE "r:name"`: 8 hex digits (address, length), PMR1 the direction, PMR2 the flag | 89h (the mover), then the bare status |
| `tpi:ropen` | RD_ROPEN ([tspico-disk.md](tspico-disk.md#rd_ropenpre-cmd)) | no | sent by the Megabank ROM for `SAVE`/`LOAD`/`VERIFY`/`MERGE "r:name"`: the name, PMR1 the statement | the bare status |
| `tpi:rmask` | RD_RMASK ([tspico-disk.md](tspico-disk.md#rd_rmaskpre-cmd)) | no | sent by the Megabank ROM before any other `r:` command: the open-stream mask, 4 hex digits, PMR1 0 | the bare status |
| `tpi:rchopen` | RD_RCHOPEN ([tspico-disk.md](tspico-disk.md#rd_rchopenpre-cmd)) | no | sent by the Megabank ROM for `OPEN #s,"r:name"[,"mode"[,reclen]]`: hex mask, block address, then "mode name"; PMR1 the stream, PMR2 the record length | 89h (the mover), then the bare status |
| `tpi:rchgrow` | RD_RCHGROW ([tspico-disk.md](tspico-disk.md#rd_rchgrowpre-cmd)) | no | sent by the Megabank ROM when `PRINT #` passes an `r:` stream's extent: hex mask, block address, length needed; PMR1 the stream | 89h (the mover), then the bare status |
| `tpi:rchclose` | RD_RCHCLOSE ([tspico-disk.md](tspico-disk.md#rd_rchclosepre-cmd)) | no | sent by the Megabank ROM for `CLOSE #s` of an `r:` stream: hex mask; PMR1 the stream | 89h (the mover), then the bare status |
| `tpi:stop` | SA_NOT_IMP | no | reserved | Report C |

Words the ROM handles itself and never sends — `tpi:tape`, `tpi:sdcard`,
`tpi:picopt`, `tpi:ts2040` — set bits of TPMODE (5DDBh;
[../rom/sysvars.md](../rom/sysvars.md)). Sent raw by machine code they are
"Unrecognized command" ([PROTOCOL.md §5.2](../../PROTOCOL.md#52-the-body)).
`LOAD "tpi:name"` is not in the table: `PROCESS_CMD` sends it to
`LOAD_TPI` ([tspico-files.md](tspico-files.md)).

[`commands_hosttest.py`](../../../src/test/commands_hosttest.py) runs
the production `DISK_FORMAT` (a new `.tap`), `RM` and `MEMBOOT` against a temporary card and
`config.ini`;
[`boot_slot_guard_hosttest.py`](../../../src/test/boot_slot_guard_hosttest.py)
pins `MEMDOCK` and `BLKRCV`'s refusal of the booted slot;
[`catalog_hosttest.py`](../../../src/test/catalog_hosttest.py) the
listings `DIR` sends.

## The handlers

### `DIR(pre, cmd)`

`tpi:dir`: the current folder.

| Form | What it does |
|---|---|
| no `CODE`, no argument | `LISTING_CHECK()` — one mount (~0.2 s) to see that the card is still the one listed and the folder unchanged ([tspico-bus.md](tspico-bus.md#listing_check)) — then `SEND_MSG2(CAT_COLOUR(lista), 1, False, True)`: the cached listing in CAT's colors. No card: `NO_CARD_REPLY`, Report J |
| no `CODE`, `tpi:dir >` | `TAPDIR` with a blank pre-header, so `CODE 0,0`, every block: `CAT ">"` (#444). Before the `r:` test and `CATALOG`; the card is not looked at, and `SD_NEEDED` lets it through with none, as `tpi:tapdir` |
| no `CODE`, `tpi:dir arg` | `CATALOG(arg)`: exactly `CAT "arg"` — another folder, a pattern, a TAP's contents ([tspico-disk.md](tspico-disk.md#catalogarg)) |
| `CODE 1,n` | `SEND_MSG("Path: <folder>", "File: <name>", 1, True)`: file `n`'s full name, shown |
| `CODE 2,n` | every file from `n` on, numbered, full names, one to a line: a blue bar with the path, a cyan title row with the count, each number on a cyan chip; `SEND_MSG2(…, 1, True, True)` |
| anything else | `BAD_CODE`, Report A |

`CODE 1,n` and `CODE 2,n` with `n` at or past the number of files: "File
index n out of range 0-N", Report 6, where N is the last index, one less
than the number of files (`File index 12 out of range 0-11` for twelve, as
in the user manual); with no files at all, "No files in this folder",
Report 6. Both are plain `SEND_MSG`, not forced, so with VERBOSE off the
2068 shows only Report 6 (the maintainer's choice, 2026-10-06: the range is
there for whoever turns VERBOSE on). Before #160 it printed the number of
files, one past the last index ([`commands_hosttest.py`](../../../src/test/commands_hosttest.py)).

Why `>` (#444): it is the mark the tape listing puts on the pointer, and no
FAT name can contain it, so no file or folder is hidden by it. `CAT ""`,
which was the tape's until then, became `IDIR`'s menu, as `MOVE TO ""` is
the folder menu.

The `CODE 1`/`CODE 2` forms work from the cached `files` list and do not
look at the card; only the plain form checks it. The full names are sent
raw: `SEND_MSG` and `SEND_MSG2` turn anything unprintable into `?`, but `|`
and `~` print as STICK and FREE there, where the plain listing (built
through `catalog.screen_name`, as `xstr` is) shows `?`. The LED is on while the listing goes out.
State read: `files`, `lista`, `TSP.cur_path`. Changes nothing but the
listing caches, through `LISTING_CHECK`.

### `IDIR(pre, cmd)`

`tpi:idir`, and `CAT ""` in ROM 2.5 (#444): pick a file of the current
folder from a menu and mount it. First `LISTING_CHECK()`
([tspico-bus.md](tspico-bus.md#listing_check)), as `CAT` does, because the
choice is an index into `files`: until #444 a card edited on a computer and
put back showed its old files here, and a number could name a file that had
gone. No card: `NO_CARD_REPLY`, Report J, no menu. `CDIR`'s `CODE 1,1` chain
comes here too, so it reads the folder it just entered a second time.
With no files: "Directory is empty:" and the path, shown, 0 OK.
Otherwise every name of `files` becomes `"%03d " + shorten_filename(xstr(name), 26)`
and `ListMenu(List, "Path:<path>", "   #  File Name", …, "Mount file",
"Mounting: ")` runs ([tspico-messages.md](tspico-messages.md#listmenulist-hdr1-hdr2-action-chosen)).
A choice is mounted with `MOUNT_FILE(cur_path + "/" + name)`
([tspico-files.md](tspico-files.md#mount_filef_name-remountingfalse)) after
the menu has ended, so the result cannot be reported to the 2068: a
failed mount reaches only the log ("Can't set or show error now", the
comment). LED on throughout. `files` holds only the indexed types — the ones `LOAD
"tpi:n"` counts ([tspico-files.md](tspico-files.md#list_dir_files)) — so the
menu offers only those.

### `PATH(pre, cmd)`

`tpi:path`: `CODE 0,0` (or none) shows "Current working dir is:" and
`public_path()`, the folder as the user sees it (`/` is the card's `TAP`
folder). `CODE 1,0`: "Current mounted file is:" and `public_fname()`, or
"No file mounted!". All shown, 0 OK. Any other `CODE`: `BAD_CODE`, A.
No card needed: the path is `TSP.cur_path`, the name `TSP.f_name`.

### `TAPDIR(pre, cmd)`

`tpi:tapdir`: the blocks of the mounted TAP, around the tape pointer.
`TAPDIR_TEXT(par1, par2)` makes the text (below); `None` from it is a bad
`CODE`: `BAD_CODE`, logged at 2, Report A, before any listing. With a TAP
mounted the text goes through `TAPDIR_COLOUR(text, v == 1)`; the
nothing-mounted notice goes as it is. Then `SEND_MSG2(…, 1, True, True)`.
Until #404 this was one function; the text was split out so `CAT #n;">"`
(`CH_CAT`, [tspico-disk.md](tspico-disk.md)) can write it into a file
without the colors.
`FWD` and `REW` chain here with `CODE 0,255` or `CODE 1,255`, and `DIR`
for `tpi:dir >` (`CAT ">"`) with `CODE 0,0`.

### `TAPDIR_TEXT(par1, par2)`

The text `TAPDIR` shows, uncolored, as one string of 32-character rows.
Works from `TSP.offset_tbl` (built by `OFF_TABLE` at mount time) and does
not touch the card.

Nothing mounted, or a mounted file that is not a `.tap` (`isTapMounted`):
the one row ` --  No .TAP file mounted!  -- `, logged at 1.

Otherwise, four header rows — `File:` and the name (27 wide), `Pointer at
block: NN, Append:on`/`off`, the column titles, 32 dashes — and then the
rows, chosen by `CODE v,n`:

| `n` | Rows |
|---|---|
| 0 | every block |
| 1–254 | the pointer's block and `(v+1)·n` blocks either side |
| 255 | a screenful: from `(v+1)·8` blocks before the pointer to `(v+1)·17` blocks after that |

| `v` | View | Row |
|---|---|---|
| 0 | every block | `>` at the pointer, else a space; then `NN offset  len Y/N  name` (`"%02d %6s  %5s %s  %-10s"` of the `offset_tbl` entry) |
| 1 | one line per file | `catalog.tap_header_rows` — the headers, and the pointer's block if it is a data block ([catalog.md](catalog.md#tap_header_rowstbl-cur_idxnone-idx10-idx2none-orphansfalse)) |
| other | — | `None`: `TAPDIR` sends `BAD_CODE`, Report A; `CH_CAT` never asks for it |

An empty table gives `<empty file>`. The
window arithmetic for `v = 1` counts blocks, not files, so `CODE 1,3`
scans six blocks each side and shows the headers among them: about `n`
programs each way on a tape of header/data pairs, as the header comment
says (until #181 it said "n headers"). Callers: `TAPDIR` with its
`CODE`, and `CH_CAT` with `0, 0` (every block).

### `SA_NOT_IMP(pre, cmd)`

The five reserved words — `tpi:config`, `tpi:delete`, `tpi:freset`,
`tpi:getconfig`, `tpi:stop` — answer "CMD OK,
but not yet implemented", Report C, not shown with VERBOSE off. They are
in the table, and in `SD_FREE`, so that the words are reserved: an
external command cannot take them (`SA_funct` is looked up first) and no
card is looked for. User manual §10.4 lists them. (`tpi:list` was the
seventh until `LIST "x"` gave it a meaning, #349, and `tpi:meminfo` the
sixth until it became the heap measurement, #384.)

### `APPEND(pre, cmd)`

`tpi:append`: whether a SAVE goes onto the end of the mounted TAP
(`TSP.append`) instead of into a new file.

| Form | Result |
|---|---|
| none (`CODE 0,0`) | "Append is ON"/"OFF", or "No .tap mounted"; shown, 0 OK |
| `CODE 1,1` (any non-zero), `on` | a TAP mounted: append on, "Append new files to:" and the name, 0 OK. None: "No .tap mounted. Append failed.", Report Q |
| `CODE 1,0`, `off` | append off, "Append is OFF", 0 OK |
| another word | `BAD_ARG`, Report A |
| another `CODE` | `BAD_CODE`, Report A |

A word argument overrides any `CODE` (`par1` is forced to 1). Only the
show form is shown with VERBOSE off. Append is turned off again by every
mount (`MOUNT_FILE`), `FORGET_MOUNT` and a different card
(`SD_REVALIDATE`); `FORMAT "x.tap"` (`DISK_FORMAT`) turns it on. `SAVE_TS`
reads it ([tspico_io.md](tspico_io.md#save_tsmq-tsp-prenone)).

### `BLKRCV(pre, cmd)`

`tpi:blkrcv`: stream the mounted ROM or cartridge image to the Z80, which
writes it into a flash or SRAM slot. Sent by the updater programs
`romupdate.bas` and `dckupdate.bas` (line 280), which `MOUNT_FILE` serves
in place of a `.ROM`, `.BIN` or `.DCK` file: mounting the image copies it
to `/TMP/temp.bin` and mounts the updater tape instead
([tspico-files.md](tspico-files.md#mount_filef_name-remountingfalse);
user manual §8.4).

1. **An image must be mounted.** Unless `TSP.f_name` ends in `.DCK`,
   `.BIN` or `.ROM` (nothing mounted, a TAP, any other file), answer "No
   ROM image mounted" / "Mount a .ROM, .BIN or .DCK", shown, Report F, and
   stop. Neither branch below would send a byte for any other file, so the
   ROM would read the tail's pre-load `01h` as "0 OK" and the updater
   would go on to erase the slot; the refusal stops it at line 280, before
   the erase (#162, #163; [`boot_slot_guard_hosttest.py`](../../../src/test/boot_slot_guard_hosttest.py)).
   On the v3 card (`board.SLOTS` false) the rest is `SLOT_WRITE(pre)`: the
   Pico writes the slot, and none of the steps below apply.
1. **Not in cartridge dock mode.** On v2 the Z80 writes the flash through
   the TS-Pico's dock, which a cartridge in the 2068's dock slot would
   answer as well. With `TSP.dock_cart` set, answer `DOCK_CART_MSG`
   ("The dock is the cartridge slot." / "Use tpi:dock CODE 2,0 first."),
   shown, Report Q, and stop. `MEMDOCK` already refuses to leave the mode
   with an image mounted, so the updater normally never gets here; this
   is the second check ([`boot_slot_guard_hosttest.py`](../../../src/test/boot_slot_guard_hosttest.py),
   `test_cart_dock`).
2. **The system slots and the boot-slot guard.** `getDock()` is the slot
   the updater will write (the DOCK slot it chose with `tpi:dock`). If
   `SYSTEM_SLOT_LOCK(mem, page)` says it is flash slot 0 ("Can't write
   Flash slot 0:" / "the Spectrum ROM."), Report Q, and stop the same
   way; the loader has refused it already. Slot 1 goes through. If
   `BOOT_SLOT_CLASH(mem, page, TSP.f_name)` says it is the slot the 2068
   is running from (for a `.DCK`, either of its two 32K slots), answer
   "Can't write Flash slot N:" / "the 2068 is running from it. Boot
   another slot first.", shown, Report Q, and stop: nothing streamed,
   nothing erased. `MEMDOCK` normally refused the slot already; this is
   the second check ([`boot_slot_guard_hosttest.py`](../../../src/test/boot_slot_guard_hosttest.py)).
3. **The image file.** `/TMP/temp.bin` must exist and, for a `.DCK`, be
   at least 65 536 bytes (`DCK_IMAGE` always writes a full 64K image).
   Otherwise "The ROM image isn't ready" / "Mount the file again", shown,
   Report F, and stop. This comes before any status because once the Z80
   has "0 OK" it erases the slot and reads blind: nothing found wrong after
   that can be reported, and an empty FIFO goes into the flash as `00h`s
   (#164).
4. **`.DCK`**: `/TMP/temp.bin` opened, then status 1 into TX (`MQ.put`),
   `MQ_READY()`, and its 65 536 bytes. An error opening it raises before
   the status, so `FAIL_CMD` answers J and nothing is erased.
5. **`.BIN`/`.ROM`**: `CODE len,offset`. If `len + offset` is past the
   end of `/TMP/temp.bin`, status 3 (Report F) after a one-second
   `BLINK_ERROR`, and nothing more. Otherwise status 1, `MQ_READY()`, and
   `len` bytes from `offset` (`len` 0: to the end of the file).
6. LED on for the transfer, off in a `finally`.

**The stream.** The updater's BASIC prints, erases the slot (`USR
32800`/`32600`) and only then runs its write loop (`USR 32870`/`32670`),
which reads port 0Eh with interrupts off and **no ready check**, one byte
every ~33 µs (117 T-states), until it has the whole image. So the bytes
are queued long before anything reads them, and must then never run dry:
an empty FIFO reads as `00h`, and that `00h` goes into the flash.

- **By DMA**, or the v3 card's queue (`tspico_io.CAN_STREAM()`), in
  `_PIECE` = 32 768-byte pieces through one buffer of that size (or the
  image's size, if smaller), allocated after a `gc.collect()`. Each piece
  is read from the file into the buffer and sent with
  `STREAM_DMA(MQ, piece, _CMD_ECHO, 3000, False, CMD_STALL_MS)` — up to
  `CMD_STALL_MS` for its first read (the erase takes seconds; before a
  `.DCK`'s second piece, BASIC prints between the two write loops), then
  3 s, since the write loop never pauses. A BREAK or SYNC (code 1) or a
  stall (code 3) raises `CmdAbort`. The channel starts at once, before the
  loop reads; there is no gate (below), because starting the stream late
  cost ten empty reads — ten `00h`s in the flash (hardware, 2026-10-03).
  Why pieces: no write loop reads more than 32 768 bytes (`romupdate`
  writes one 32K slot, `dckupdate` two, with BASIC between them), so a
  piece's channel ends as its loop does and the next piece is read while
  BASIC runs. Until #372 the whole image went into one buffer, and a
  64K `bytearray` can't be counted on in a v2 Pico's heap: its largest
  free block was about 113K after boot and about 52K some commands later
  (hardware, 2026-11-05). When it failed, a `.DCK` fell to the hand loop
  below, which can't keep up with the write loop: `00h`s
  in the flash, and the Pico blocked in `put()` on bytes the Z80 would
  never read, deaf to the loader's `tpi:close` (its Report J).
- **No channel free**: that piece from the buffer, the first `GATE` = 8
  bytes through `CMD_PUT`, the rest with `MQ.put`.
- **No DMA, or no room for the buffer**: the file is read 256 bytes at a
  time into one buffer; the first 8 bytes through `CMD_PUT`, then
  `MQ.put` byte by byte. Too slow for the write loop on v1.29
  *(observed with a `.DCK`, 2026-11-05)*.

Why the gate: if BASIC never reaches the write loop — BREAK during the
PRINTs or the erase, or an error — nothing ever reads, and a plain
`MQ.put()` on the full FIFO blocked for ever: the Pico deaf even to the
next command's SYNC until a power cycle (2026-09-30 audit; #69 had moved
every other output path to `CMD_PUT` but not this one). Eight bytes is
more than the 4-deep FIFO and the status byte, so once they are in, the
Z80's loop is running and will read to the end; from there the fast
`put()` is kept, because `CMD_PUT`'s check on every byte would eat into
the 33 µs. A 2068 reset in the middle of the write loop still leaves the
Pico in `put()` on the non-DMA paths — and a half-written slot, which
needs a power cycle anyway (the comment at 5380–5405).

Beware:

- The status still goes out before the stream, so a read error part way
  through (after the checks above) cannot reach the 2068: it is raised,
  `PROCESS_CMD` logs it and `FAIL_CMD` answers J, and the 2068, already in
  its write loop, takes that status byte as data and then reads an empty
  FIFO for the rest *(inferred)*. The slot is half-written either way. Before #164 the `.DCK` path also sent the status
  before opening the file, and only printed an error opening it.
- The status and the stream use `MQ.put` directly; at this point TX is
  empty (the command body has just been read), so the first `put`s cannot
  block.

### `CDIR(pre, cmd)`

`tpi:cd`: change the current folder. The ROM's `MOVE TO "x"` arrives as
`tpi:cd x` (so `MOVE TO "-"` is `tpi:cd -`) and `MOVE TO ""` as `tpi:cd`
alone, the menu below ([../rom/exrom-fdd.md](../rom/exrom-fdd.md)).

**With a name** (`getArgs`, as typed): `ChangeDir(name)` does the work and
the card access — `..`, `/`, `-` (back to the previous folder), paths
relative or from `/`, never above the card's `TAP` folder
([tspico-files.md](tspico-files.md#changedirpotential_new_path-sdactivefalse)).
It returns `(status, message)`. Then:

| `CODE` | After a successful change |
|---|---|
| none, `0,x` | `SEND_MSG(message, "Current: <path>", 1)`, not shown |
| `1,0` | the new folder's listing: `SEND_MSG2(CAT_COLOUR(lista), 1, False, True)` |
| `1,1` | `IDIR` (with a blank `pre`): pick a file to mount |
| `1,2` | `DIR` with `CODE 2,0`: the full names |
| `2,0` | the message, shown |
| `1,3` and above, any other | the message, not shown |

A failed change (status F, "OS error changing to:", or Q) always gets the
message with its status, not shown unless `CODE 2,0`. No `CODE` value is
refused: an unknown one behaves like none.

**Without a name**: a menu of folders through `ListMenu` — the folders of the current folder (`dirs`), with `..` in
front unless the current folder is the top (`public_path` is `/TAP`); or,
with any non-zero second `CODE` number (`CODE 0,1` in the manual), every
folder on the card: `ACTIVATE_SD`, `GET_DIRS` walks the card, then
`DEACTIVATE_SD` and `ACTIVATE_MQ` in a `finally`, before the menu (the
menu talks to the 2068, so the card can't stay active). The list is the
menu's own; until #384 it was a module list (`alldirs`) built at every
card mount and kept current by `MDIR`, ERASE, FORMAT and `tpi:ren`. A choice goes to `ChangeDir` after the menu has ended,
so its result is not reported. `par1` is ignored here. LED on during the
menu.

State: through `ChangeDir`, `TSP.cur_path`, `prev_path`, the listing
caches, MicroPython's current directory. Needs the card (the gate), and
`ChangeDir` mounts it; an `ACTIVATE_SD` failure there propagates to
`FAIL_CMD` (Report J).

Beware: the empty-list guard of `ListMenu` covers a folder with no
subfolders at the top ("(no items available)"); elsewhere the list always
has `..`. The `CODE 1,1` and `1,2` chains pass `cmd` on, which `IDIR`
ignores and `DIR` reads only for an argument — `DIR`'s `getArgs(cmd)` is
the folder name, but with `par1 = 2` the argument is not used.

### `FWD(pre, cmd)`

`tpi:ffw`: move the tape pointer forward. `n` is the second `CODE`
number, at least 1.

| `CODE` | Move |
|---|---|
| `0,n` or none | `n` blocks |
| `1,n` | `n` blocks, then `TAPDIR` with `CODE 0,255` |
| `2,n` | `n` files |
| `3,n` | `n` files, then `TAPDIR` with `CODE 1,255` |
| `4,x` and above | `BAD_CODE`, Report A |

- Nothing (or not a `.tap`) mounted: "No .tap file mounted", 0 OK, logged.
- The pointer on the last block already: "Can't FWD. Already at end.",
  0 OK.
- **By blocks**: `tap_idx += n`, clamped to the last block. The pointer
  can stand on the last block but never past it.
- **By files**: the `n`-th header block after the pointer, a header being
  a block whose `offset_tbl` entry has `Y` in its "header?" column. The
  scan stops before the last block (which, being last, has no data block
  and is never a file's start). Fewer than `n` headers found: the last one
  found; none, and the pointer was on a header: it stays, and the answer
  is "Can't FWD. No later file.", 0 OK, with no `TAPDIR` (before #170 it
  said "Moved ahead to block # i" without moving); none, and it was not:
  the last block.
- After a move: `TSP.offset` = the new block's offset, `gc.collect()`,
  "Moved ahead to block # i" (logged at 0), and either the `TAPDIR`
  listing or `SEND_MSG(msg, "", 1)`, not shown.

The next `LOAD ""` starts at the pointer (`LOAD_TS` serves `offset_tbl`
from `tap_idx`; [tspico_io.md](tspico_io.md#load_tspre-mq-tsp)). Every
answer is 0 OK except a bad `CODE`, including "nothing mounted"; with
VERBOSE off the user sees nothing in either case. No card needed:
`offset_tbl` is in RAM. [`commands_hosttest.py`](../../../src/test/commands_hosttest.py)
pins the by-file moves.

### `GETHELP(pre, cmd)`

`tpi:help`: help text through `SEND_MSG2` (shown whatever VERBOSE says),
`expandKeywords` off, `colour` on; a silent not-found (`CODE 0,2`, below) sends only the
status, through `SEND_STATUS`.

- **A bad `CODE`**: anything but `CODE 0,0` to `0,2` (`par1` not 0, or
  `par2` over 2) is refused before the card is touched: `BAD_CODE`'s
  "HELP: Bad CODE 5,1", Report A, logged as an error. Before this check
  `par1` was ignored, so `CODE 5,1` acted like `CODE 0,1`.
- **No argument**: the quick help built into the firmware, 32-column
  lines: how to ask for more (`tpi:help command`, `tpi:help ?`), the No
  File menu and the scroll keys, then short sections on the common
  commands (navigating, `CAT`, mounting, loading from the mounted file,
  the disk keywords, a few `tpi:` commands), and a list of topics for the
  rest. In color (Ryan, 2026-12): the title in INVERSE (`INV1_`, `INV0_`),
  the commands in `BLUE_`, the section headings in a local `CYANP_` (cyan
  paper, contrast ink), the rest `PLAIN_`. It no longer lists every
  `SAVE "tpi:..."` form with its `CODE`
  options; the topic files carry those. If external commands are loaded,
  a list of their words follows. Status 1. The summary is a literal in
  the code (5886–5968); it must be kept in step with this description by
  hand.
- **`?`**: the topics: every `*.txt` in `/sd/help` (sorted, without the
  extension, names starting with `.` skipped), packed into 32-column
  lines.
- **A topic**: `/sd/help/<topic>.txt` (the topic lower-cased; the card is
  case-insensitive anyway), read whole, every character but CR and LF
  passed through `catalog.screen_name` — so `| ~ { }` and anything
  non-ASCII show as `?` — while line ends, and the `\*` that `SEND_MSG2`
  turns into ©, are kept. Unreadable: "Failed to read help file:",
  Report R.
- **A topic that isn't there**: what happens depends on the second `CODE`
  number (`par2` from `PARAMS`; the first must be 0, above), so a program
  can ask for help that may not be on the card (#333):
  - none, or `CODE 0,0`: 'Help for "x" not found', Report F, logged as a
    warning.
  - `CODE 0,1`: the same message, logged as a warning, but status 0 OK.
  - `CODE 0,2`: no message, nothing logged, status 0 OK.
- No `/sd/help` folder: "SD card help folder not found.", Report Q.

With an argument the handler mounts the card itself (`ACTIVATE_SD`, not
in a `try`) and gives it back before answering; the card gate has already
probed for a card, since a topic needs one (`SD_NEEDED`'s special case).
An error in `os.ilistdir` or `ACTIVATE_SD` reaches `FAIL_CMD`, Report J.
The help files are written for the 2068's screen: short lines, CR, LF or
CR LF line ends (the comment at 5795–5797). Error statuses are logged.

### `GETINFO(pre, cmd)`

`tpi:info`: the TS-Pico's state, one screen.

1. `SD_PROBE()` first, so the card is reported as it is now and not as the
   last command left it; a card taken out since shows as gone, a different
   one is read afresh, and the space line is the new card's. One mount,
   ~0.2 s (five tries, once, for a card that has just been pulled).
2. The flash's size and free space from `os.statvfs("")`. The current
   directory is the flash's root at this point: `DEACTIVATE_SD` has just
   unmounted `/sd` *(inferred: MicroPython moves the current directory to
   the root when its filesystem is unmounted)*.
3. The screen, chosen 2026-10-02: a cyan " TS-Pico " badge on a blue strip
   (red when there is no card), " interface status", the © line, then
   label/value rows with the labels in blue. The labels, the © line and
   the red `none` are `BLUE_` and `RED_`, colored ink on its own white
   paper; the values are `PLAIN_`, contrast ink on the screen's paper; the
   screen ends with `NORMAL_` (#370):

   | Label | Value |
   |---|---|
   | Firmware | `TSP.FW_VERSION`, and "uPython" with MicroPython's version |
   | ROM | what the ROM said: `rom_id` from this command's pre-header as major.minor (`25h` → "2.5", #227); `TSP.ROM_VERSION` from `config.ini` only for a ROM that sends `FFh` ([tspico-state.md](tspico-state.md#rom_id)) |
   | Build | `BUILD_FIT(BUILD_VERSION, 22)` |
   | Board | `board.LABEL` padded to six columns (`V2.2` on the v2 board, `V3` on the v3 card; [board.md](board.md#label)), and the log level |
   | Free RAM | `gc.mem_free()` in kB |
   | Flash | size and free space |
   | SD card | size and free space (`sd_space`, from the last listing), or `none` in red |
   | Boot, Dock | `getBoot()`, `getDock()`: memory (1 SRAM, 2 flash) and slot; Dock is `cart` in cartridge dock mode (`TSP.dock_cart`) |
   | Append, Verbose | on/off |
   | Mounted | `public_fname()` or `none` |
   | Block | for a TAP: the pointer's block number, what it is and the name of its file, fitted into 22 columns |
   | Path, Files | `public_path()`, the number of indexed files |

4. `SEND_MSG2(msg, 1, True, True)`.

The Block row: a header block shows its name and the name in the next
block's entry (the data); a data block shows "Data block" (or "Data" when
the name is long) and its own entry. A TAP that ends in a header (an
append cut short) used to raise `IndexError` reading the next entry, and
`tpi:info` gave Report J (2026-09-30 audit); now it says "no data". A
line of 34 characters wrapped "ck" onto a line of its own (the emulator,
`tools/emu`, 2026-10-04); now the name gives way, not the type.

No card needed (`SD_FREE`): it is the command to run when the card is the
problem. `sd_state_hosttest.py`'s `test_info` pins the card lines;
`screen_colour_hosttest.py`'s `test_info_board` pins the Board line on
both boards.

### `MEM_STEP`

256: the precision, in bytes, to which `LARGEST_BLOCK` finds the largest
block. A `const`, so the search's arithmetic uses the number itself.

### `LARGEST_BLOCK()`

The size of the largest `bytearray` the heap can give now, to `MEM_STEP`
bytes: a binary search between 0 and `gc.mem_free()`, trying
`bytearray(mid)` and keeping the size when it fits. It exists for
`tpi:meminfo` (#384). The heap's free memory comes in pieces, and a buffer
needs one piece: on the v2 board the largest was ~113K after boot and ~52K
a few commands later while the total stayed near 190K (#372, hardware
2026-11-05). This number says whether a 32K or 64K buffer would fit; the
total does not. MicroPython has no call that returns it:
`micropython.mem_info()` prints "max free sz" and returns nothing.

A size that doesn't fit makes the allocator collect garbage and try again
before it raises `MemoryError` *(MicroPython's `gc_alloc`, per its
docs)*, so each miss costs a collection: about ten tries and some tens of
milliseconds in all *(inferred: hardware not yet timed; `MEMINFO`
reports the time)*. Each size that fits is dropped at once, so the next
try can use the same space. Diagnostic only: nothing in normal running
calls it. `memcheck_hosttest.py` (`test_largest`) runs it against a fake
heap whose largest block is smaller than its free total.

### `MEMINFO(pre, cmd)`

`tpi:meminfo [tag] [map]`: measure the heap, for the heap fragmentation
work (#384) and [`tools/memcheck.py`](../../../tools/memcheck.py), which
runs `basic/SD/TAP/test/memtest.bas` on the 2068 and collects the lines.

1. `gc.collect()`, then `gc.mem_free()`, `gc.mem_alloc()` and
   `LARGEST_BLOCK()`, then collect again (the search's misses), timed in
   ms. These come before the command allocates anything of its own, so
   its strings aren't in the numbers.
2. The words after the command are the tag, joined with `_` (`-` if
   none); the word `map`, in any case, is taken out of it and asks for the
   heap map.
3. One line to the USB console with `print`, whatever `TLM_ENABLED`
   says, and the same line to the log at level 4 (`SPECIAL`, kept at any
   log level):

   `MEM tag=… free=… alloc=… largest=… files=… dirs=… lista=… blocks=… ms=…`

   Bytes for the first three. The others are what the firmware keeps
   between commands that grows with the card: `len(files)`, `len(dirs)`,
   `len(lista)` (characters) and the mounted tape's block
   count (`TSP.offset_tbl`).
4. With `map`, `micropython.mem_info(1)` between `MEM map begin tag=…`
   and `MEM map end tag=…` lines: the header numbers ("max free sz" in
   16-byte blocks), then the heap map, one letter per 16-byte block, 64
   blocks a line. The map goes to the console only (a few hundred lines);
   `tools/memcheck.py` summarizes it.
5. `SEND_MSG("Free nK, largest nK", tag, 1, True)`: shown even with
   VERBOSE off, since it was asked for.

No card needed (`SD_FREE`). Pinned by `memcheck_hosttest.py`
(`test_meminfo`).

### `GETLOG(pre, cmd)`

`tpi:log`: show or clear `/activity.log`, the log on the Pico's flash
([tspico-files.md](tspico-files.md#save_log)).

| Form | Result |
|---|---|
| none | the whole log, `SEND_MSG2(text, 1)` |
| `CODE 0,n` | the last `n` bytes (the whole log if it is shorter) |
| `clear` | `SEND_MSG_PROMPT_YN("Clear the log file (y/N)?")`; `Y`: `CLEAR_LOG()`, nothing more sent; anything else: nothing done, logged at 0 |
| `clear` `CODE 255,0` | `CLEAR_LOG()` with no question; "Log file was cleared", 0 OK |
| (any form that shows the log) with no `/activity.log`, or an empty one | "The log is empty", 0 OK |
| another word | `BAD_ARG`, Report A |
| `CODE a,b`, `a` not 0 (without `clear`) | `BAD_CODE`, Report A |

`CLEAR_LOG` failing: with `CODE 255,0`, "Couldn't clear log file", Report Q
(before #165's fix the `CODE` check below overwrote it with "LOG: Bad CODE
255,0", Report A). After the Y/N prompt, nothing: the prompt was the
whole answer (function 86h ends the exchange once the key is back), so a
message then would sit unread in TX; `CLEAR_LOG` has logged the failure
(#165).

No log: a fresh flash has no `/activity.log` until the first `LOG()` at or
above `LOG_LEVEL`. `os.stat` failing, or a size of 0, answers "The log is
empty" before the LED goes on; before #166 the `OSError` reached
`FAIL_CMD`, Report J.

Reading: the requested part is read into one `bytearray` and decoded as
UTF-8. The log is trimmed to 64 KB only at boot, so in a long session it
can outgrow the heap: `MemoryError` gives "Log file too large", Report Q
(use `CODE 0,n`); any other read error (a damaged log, a seek into the
middle of a UTF-8 sequence) "Couldn't read the log file", Report Q,
logged. The buffer is dropped before `SEND_MSG2` builds its pages. LED on,
off in a `finally`.

Why the `try` covers only the read (the comment at 6244–6262; 2026-09-30
audit): it was a bare `except:` around the read **and** `SEND_MSG2`. A
BREAK at the "Scroll?" prompt raises `CmdAbort`, a `BaseException`, which
a bare `except:` catches: `GETLOG` ate the BREAK and then sent "Log file
too large" to a 2068 that had stopped listening. Now `CmdAbort` passes
through to `PROCESS_CMD` ([`audit_fixes_hosttest.py`](../../../src/test/audit_fixes_hosttest.py)).

Beware:

- A failed clear after `Y` is in the log only; the 2068 shows nothing.
- No card needed: the log is on the flash.

### `LOGLEVEL(pre, cmd)`

`tpi:loglevel`: show or set `TSP.LOG_LEVEL`, the lowest level `LOG` keeps
([tspico-files.md](tspico-files.md#logmsg-level)).

- None: "LOG level is n LABEL" (`LOG_LABELS`: INFO, WARNING, ERROR,
  CRITICAL, SPECIAL for 0–4), shown, 0 OK.
- `CODE 1,n` or `tpi:loglevel n` (a word argument forces `par1 = 1`;
  not a number: `BAD_ARG`, A): `n` above 4 is "Bad log level: n",
  Report A; otherwise set, "LOG level set to n LABEL", 0 OK.
- Another `CODE`: `BAD_CODE`, A.

The setting is not written to `config.ini`: it lasts until power-off
(`LOAD_CONFIG` reads the boot value; [tspico-dispatch.md](tspico-dispatch.md#load_config)).
Level 4 (SPECIAL) keeps only what is logged at 4.

### `MDIR(pre, cmd)`

`tpi:md name`: make a folder in the current one. `name` is
`getArgs(cmd).strip()`, as the other commands take theirs; before #174 it
was `cmd[10:]`, so a second space after `tpi:md` became part of the name.

1. No name: "MD: Filename required", Report A.
2. `.`, `..`, or a name with `/`, a character below space or above `~`, or
   any of `:*?\|"<>`: "MD: name not allowed:" and the name, Report F,
   nothing made. One folder only: `FORMAT "a/b/"` makes paths, and a
   leading `/` would have made the folder on the Pico's own flash.
3. `ACTIVATE_SD()` (not in a `try`), `os.chdir(TSP.cur_path)`; from here
   the name is used as `cur_path/name`, whatever the current directory.
4. A folder of that name exists: 'MD: directory "x" exists', **Report 8**
   (`_7_8_EOF`) — so that `CODE 1,0` can still go into it (below). A file:
   'MD: file "x" exists', Report F.
5. Otherwise `os.mkdir`; the listing is re-read (`DIR_FILES`)
   unless `CODE 1,0` (the change of folder re-reads it). `OSError`: "MD: OS error creating:", Report Q.
6. `DEACTIVATE_SD()`, `ACTIVATE_MQ()`.
7. With `CODE 1,0`, and the folder made or already there: `CDIR` with
   `CODE 2,0` and a `tpi:cd <name>` built from the clean name — the
   change, and its message shown. Otherwise
   `SEND_MSG(message, name, status)` ("Created dir: " and the name, not
   shown).

The manual's reports for `tpi:md` (8, F, A) match the code
([`commands_hosttest.py`](../../../src/test/commands_hosttest.py)).

### `SLOT_WRITE(pre)`

`tpi:blkrcv` on the v3 card (phase 5 step 4,
[docs/v3-slots-proposal.md](../../v3-slots-proposal.md)): the Pico writes
the mounted image into the slot itself. `BLKRCV` hands over to it once an
image is known to be mounted and `board.SLOTS` is false. The v2 flow, where
the Z80 erases and programs the flash while the Pico streams, doesn't exist
there. `MOUNT_FILE` serves `romupd3.tap` or `dckupd3.tap` on v3, which ask
romupdate's questions and end in `SAVE "tpi:blkrcv" CODE m,s`.

1. `mem, slot = PARAMS(pre)`. `mem` not 1 or 2, `slot` above 15, or, for a
   `.DCK`, an odd slot or one above 14: "Wrong values, MEM=…, PAGE=…" / "MEM
   1..2, PAGE 0..15 (even for a .DCK)", shown, Report A, logged. Nothing
   written.
2. `SYSTEM_SLOT_LOCK(mem, slot)` ([tspico-files.md](tspico-files.md)): flash
   slot 0 (or a `.DCK` there), "Can't write Flash slot 0:" / "the Spectrum
   ROM.", shown, Report Q, logged at level 1. Nothing written. Flash slot 1
   and SRAM slot 0 are written as any other.
3. `board.write_slot(mem, slot, "/TMP/temp.bin")` ([board.md](board.md#board_v3py)).
   This pads a short image to 32K, puts a 64K one (a `.DCK` after
   `DCK_IMAGE`) into the even slot and the next, and reloads the dock if
   those slots are in it. An `OSError` (a full flash) or `ValueError` (an
   image that doesn't fit): "Writing the slot failed" and the reason, shown,
   Report F, logged at level 2.
4. "Wrote Flash slot N" (or "slots N-M", or SRAM), `SEND_MSG`, 0 OK, logged
   at level 1. The updater prints its own "OK".

Nothing reaches the Z80 but the message, so v2's stream gate and DMA have no
counterpart here. A booted slot is written like any other: the 2068 runs
from the card's SRAM copy, and the new ROM takes effect at the next boot or
`tpi:boot`, also a `tpi:boot` to the slot booted now (`write_slot` marks
it stale, `MEMBOOT` passes `reboot=True`). `romupd3` says so before it asks for confirmation. It
won't offer flash slot 0 ("locked"), and asks "ABSOLUTELY SURE" before
slots 1 to 3. Checked on proto1
(2026-10-10): a 32K `.ROM` written to flash slot 5 matched byte for byte
and booted with `tpi:boot`, and Pro/File's 16K `.DCK` wrote its chunks 4–5
into flash slots 6–7 and ran from the dock. `NO_SLOTS`, which refused here
until then, is gone.

### `MEM_NAME`

`(None, "SRAM", "Flash", "SD")`: the MEM codes' names for `MEMBOOT`'s "No
ROM in … slot s".

### `MEM_MAX()`

The highest MEM that `tpi:boot` and `tpi:dock` take: 3 where
`board.SD_SLOTS` is true (the v3 card: a slot file on the SD card), else 2.
`MEMBOOT` and `MEMDOCK` check against it and name it in "OK values:
MEM=1..n", and `LOAD_CONFIG` builds its valid `ROM_SM` values from it.

### `SD_SLOTS_CALL(need, fn, *args, **kw)`

`fn(*args, **kw)`, with the SD card mounted on `/sd` around it if `need` (a MEM 3
slot is about to be read; [board.md](board.md#sd_slots_dir)). The mount is
`ACTIVATE_SD()`; one that fails (no card, or it won't mount) is ignored,
because the board then reads the flash slot of the same number and returns
a note saying so. Afterwards, whatever happened, `DEACTIVATE_SD()` and
`ACTIVATE_MQ()`, as `SD_CALL` does. Unlike `SD_CALL` it turns no error into
a message: `fn`'s own errors pass through. `MEMBOOT` uses it for
`rom_slot_empty` and `map_slots`, `MEMDOCK` for `map_slots`; a command not
on MEM 3 calls `fn` straight, with no mount.

### `MEMBOOT(pre, cmd)`

`tpi:boot` (and `tpi:memboot`): which ROM the 2068 runs — the BOOT
memory (1 SRAM, 2 flash, and on the v3 card 3 SD) and slot (0–15). The two settings live in
`TSP.ROM_SM` bits 0–1 and `TSP.bank_sm` bits 0–3, the words the `set_ctrl`
and `sel_bank` state machines take ([pio.md](pio.md#set_ctrl),
[tspico-state.md](tspico-state.md#pico_status__init__self-init_values)).

- None: "BOOT is MEM=m, PAGE=s" (`getBoot()`), shown, 0 OK.
- `CODE 0,s` (s ≠ 0), `CODE m,x` with m > `MEM_MAX()` (2, or 3 on the v3
  card), or a slot above 15: "Wrong values, MEM=…, PAGE=…" / "OK values:
  MEM=1..2, PAGE=0..15" (1..3 on v3), Report A, logged; nothing changes.
- `CODE m,s` for an empty slot, where `board.rom_slot_empty(m, s)` is true
  (the v3 card: no 32K `/slots` file, and for MEM 3 none on the SD card
  either; v2 can't tell and says false): "No ROM in Flash slot s" (or SRAM,
  SD), "Nothing changed", shown, Report F, logged. `TSP`, `config.ini` and
  the ROM stay as they were. For MEM 3 the check runs in `SD_SLOTS_CALL`,
  with the card mounted.
- `CODE m,s`:
  1. `ROM_SM`'s low two bits become `m`, `bank_sm`'s low nibble `s`.
  2. `config.ini` is read, `ROM_SLOT = s` and `ROM_SM`'s low bits = `m`
     (the DOCK bits as the file has them, default 10), and written back.
     `LOAD_CONFIG` at the next power-on uses that boot setting **once** and
     puts flash slot 1 back ([tspico-dispatch.md](tspico-dispatch.md#load_config)):
     a ROM that hangs the 2068 can be escaped by a power cycle.
  3. "Change ROM to MEM=m, PAGE=s", `SEND_MSG` (not shown), logged.
  4. 0.1 s sleep, then `board.map_slots(TSP.ROM_SM, TSP.bank_sm,
     reboot=True)`, on v2
     `ROM.put(TSP.ROM_SM)` and `BANK.put(TSP.bank_sm)` ([board.md](board.md)):
     the ROM changes under the running 2068 at once. `SEND_MSG` has only
     waited for TX to empty; the Z80 is still finishing the statement in
     the old ROM. The sleep is kept (audit §4) because nothing measured
     says it can go. The manual's advice — follow it with `NEW` or a reset
     — is because the 2068 is now running code it did not start in. On the
     v3 card `map_slots` resets the 2068 into the new ROM instead (200 ms,
     `tsbus.switch`; [board.md](board.md#board_v3py)), a clean start;
     `reboot` makes it load the slot even when it is the one booted now,
     if `tpi:blkrcv` has rewritten it since (otherwise the same slot loads
     nothing and doesn't reset). For
     MEM 3 `map_slots` runs in `SD_SLOTS_CALL`, and its note ("no SD slot
     s: used flash slot s") is logged at level 1; the answer has gone
     already.

`config.ini` is opened by the relative name `"config.ini"`; this relies on
the current directory being the flash root, as it is after any SD access
*(inferred, as for `GETINFO`)*. A failure to write it raises and reaches
`FAIL_CMD` (Report J) — after `TSP` has changed but before the ROM switch.
`commands_hosttest.py` pins that both halves are saved, that `LOAD_CONFIG`
uses them once, and that MEM 3 is refused on v2;
`board_v3_hosttest.py` that the v3 card takes it, from the SD card or
flash, and that an SD boot is one-shot too. The single-port code's
`WAIT_TX_RECEIVED()` after the switch is left commented out.

Beware: never boot a slot that has not been written since power-on (SRAM
is empty at power-on), and never rewrite the slot you booted from
(`BLKRCV`'s and `MEMDOCK`'s guard: on 2026-09-28 a test ROM booted
from flash slot 4 was told to rewrite slot 4, and both machines hung with
the slot half-written).

### `DOCK_CART_MSG`

`("The dock is the cartridge slot.", "Use tpi:dock CODE 2,0 first.")`:
the two lines `ZX48` and (v2) `BLKRCV` refuse with in cartridge dock
mode, shown, Report Q. Both need the TS-Pico's own dock: ZX Spectrum mode
runs the Spectrum ROM from it, and v2's updaters write the flash through
it.

### `SET_DOCK_CART(on)`

Turns cartridge dock mode on or off: `TSP.dock_cart`,
`board.dock_cart(on)` ([board.md](board.md)), and `DOCK_CART` in
`config.ini`, read, set and written back (a `config.ini` that won't read
is started afresh with only that key). Kept there because the mode has to
last through a restart: the 2068 ROM looks for an LROS cartridge just
after a reset, and a cartridge is usually fitted with the power off. It
doesn't apply the change; `MEMDOCK`, its only caller, calls
`board.map_slots` next. Why the mode exists: a cartridge in the 2068's
dock slot answers the same /ROSCS reads as the TS-Pico's dock, so two
devices drove the data bus ([the
proposal](../../dock-cartridge-proposal.md)).

### `MEMDOCK(pre, cmd)`

`tpi:dock` (and `tpi:memdock`): what appears in the 2068's DOCK
(cartridge) bank — memory in `ROM_SM` bits 2–3, slot in `bank_sm` bits
4–7, or, in cartridge dock mode, the cartridge in the 2068's own dock
slot. The slot is not saved in `config.ini`: it lasts until power-off.
Cartridge dock mode is saved (`SET_DOCK_CART`). On the v3 card
the change is live as on v2. A flash dock is read-only there, and a RAM
dock is saved back to its slot file before it's switched away
([board.md](board.md#board_v3py)). The v3 card also takes MEM 3, slot s
from the SD card's `/slots/Fnn.bin`, read-only, with flash slot s standing
in for a missing file or card ([board.md](board.md#sd_slots_dir)).

| `CODE` | Result |
|---|---|
| none | "DOCK is MEM=m, PAGE=s", or "DOCK is the cartridge slot", shown, 0 OK |
| `0,1` | "DOCK was previously:" and `TSP.dck_prev_mem`/`dck_prev_slot`, or "the cartridge slot" if `TSP.dck_prev_cart`, shown, 0 OK |
| `0,2` | swap to the previous setting (as `CODE prev_mem,prev_slot` below, and into or out of cartridge dock mode as `dck_prev_cart` says; after a restart in the mode the previous setting is the kept slot, so it leaves the mode): "Change DOCK to MEM=m, PAGE=s" naming the setting swapped to, and "Swapped with previous setting" |
| `0,3` | cartridge dock mode, below. Already on: "DOCK is the cartridge slot", shown, 0 OK, nothing changed |
| `0,4`…`0,15` | `BAD_CODE`, Report A |
| `m,s` (m 1–2, or 1–3 on v3) | change, below |
| `m` > `MEM_MAX()` or `s` > 15 | "Wrong values, …" / "OK values: MEM=1..n, PAGE=0..15", Report A |

The change: `BOOT_SLOT_CLASH(m, s, TSP.f_name)` — with a ROM or DCK image
mounted, this is the updater choosing the slot it is about to erase, and
the booted slot is refused: "Can't write Flash slot N:" / "the 2068 is
running from it. Boot another slot first.", shown, Report Q, nothing
changed ([tspico-files.md](tspico-files.md#boot_slot_clashmem-page-f_name)).
Flash slot 0 skips that check (`SYSTEM_SLOT_LOCK`): `tpi:blkrcv` refuses
it anyway, and refusing 2,0 with a `.DCK` mounted stopped `dckupdate.bas`
putting the DOCK back to its default after a failed `tpi:close` (#372).
Otherwise the old setting becomes the previous one, the new is written
into `ROM_SM`/`bank_sm`, `board.map_slots` (on v2 `ROM.put`, `BANK.put`)
switches the bank, and only then is "Change DOCK to MEM=…, PAGE=…" sent
(not shown). For MEM 3 `map_slots` runs in `SD_SLOTS_CALL`, and if flash
stood in for the SD card its note makes the second line "No SD slot: used
flash" (unless a swap already filled it); the log line carries the note. The order matters on the v3 card, where the switch copies
64K into SRAM (and saves a RAM dock back) with the DOCK unserved for
about 0.7 s: answering first let a program's next statement `PEEK` an
empty dock (found by `tools/hwcheck.py`, 2026-10-10). On v2 the switch is
two FIFO puts and the order changes nothing.

**Cartridge dock mode** (`CODE 0,3`, or a swap into it): the DOCK slot
stays as it is in `ROM_SM`/`bank_sm`, kept for when the mode ends, the
current setting becomes the previous one, and `SET_DOCK_CART(True)` runs
before `board.map_slots`. On v2 `map_slots` then puts `set_ctrl` a word
with the dock bits 11, enabling neither chip on a dock read; on the v3
card DOCK serving goes off and stays off, a RAM dock saved back first
([board.md](board.md)). The answer is "DOCK is the cartridge slot" /
"Restart to run the cartridge", shown whatever `VERBOSE` says, 0 OK.
`MEM 3` slots don't mount the SD card for it.

Any slot code (or a swap out) ends the mode: `SET_DOCK_CART(False)`,
then the switch, then "Change DOCK to MEM=…, PAGE=…" / "Take the
cartridge out first", shown: the firmware can't tell whether a
cartridge is fitted. With a `.ROM`, `.BIN` or `.DCK` mounted, leaving
the mode is refused first: that's `romupdate`/`dckupdate` picking a slot
it will write through the dock, with the cartridge presumably still in.
"The dock is the cartridge slot." / "Take it out, close the file, then
tpi:dock CODE 2,0.", shown, Report Q, nothing changed.
[`boot_slot_guard_hosttest.py`](../../../src/test/boot_slot_guard_hosttest.py)
(`test_cart_dock`) and
[`board_v3_hosttest.py`](../../../src/test/board_v3_hosttest.py) pin the
mode on both boards. Not tried on hardware yet.

The message is built from the setting written, so after a swap it names
the setting swapped to; before #161 it was built from the `CODE` and read
"Change DOCK to MEM=0, PAGE=2". Beware: `CODE 0,0`'s show form is reached only after
the range check, so `CODE 0,16` is "Wrong values", not a show.
[`boot_slot_guard_hosttest.py`](../../../src/test/boot_slot_guard_hosttest.py)
pins the refusal before the DOCK moves or a byte is streamed, the swap's
message, and that another slot, the other memory, plain DOCK use with nothing mounted and a
`.DCK` spanning slots n and n+1 still go through.

### `MODEM(pre, cmd)`

`tpi:modem`: the v3 card's TS2050 modem, the 8251 at 73h/77h bridged to
the ESP32-C3 running Zimodem
([board.md](board.md#modem_startmode-baudnone-idle_minnone),
[tsbus.md](tsbus.md#modem2050h-modem2050c),
[docs/v3-modem-proposal.md](../../v3-modem-proposal.md)). Not in the card
gate (`SD_FREE`): it needs no card.

- No `board.HAS_MODEM` (v2): "No modem on this board", shown, Report F.
- No argument: `board.modem_status()` as "Modem: *mode* mode, ESP32
  *off/starting/on*" / "Line *state*; *n* calls, *m* made", shown, 0 OK.
  The line state is the 2068 one (on-hook, dialling, connected …); in
  Hayes mode the second line starts "Flow on" or "Flow off" instead.
- `2050`, `hayes` or `off` (any case): saved as `MODEM_MODE` in
  `config.ini` (read, changed, written back, as `MEMBOOT` does), then
  `board.modem_start(mode)`: "Modem: *mode* mode", `SEND_MSG` (not shown),
  logged at 0. "off" leaves 73h/77h unanswered and switches the ESP32 off;
  the others set the 8251 up again as at power-up, on-hook, and leave the
  ESP32 as it was.
- `flow on` or `flow off` (any case): `board.modem_flow`, Hayes mode's
  XON/XOFF toward Zimodem, for a program that has sent it `ATF1` and
  dials with X (`ATDTX`, #301).
  "Modem: flow on" or "Modem: flow off", `SEND_MSG` (not shown), logged
  at 0. Not saved: any mode change, or the next start, turns it off. In
  2068 mode it has no effect (2068 mode's own flow control runs while
  connected; #302).
- Anything else: `BAD_ARG("MODEM", arg)` and "2068, hayes, off or flow
  on/off", Report A.

There is no `CODE` form. `board_v3_hosttest.py` pins the answers, the saved key,
and that flow isn't saved.

### `SAY(pre, cmd)`

`tpi:say`: the v3 card's speech ([speech.md](speech.md),
[docs/v3-speech-proposal.md](../../v3-speech-proposal.md)). Speaks English,
or SP0256-AL2 allophones by name in `[brackets]`, after anything still being
said, and returns at once: the card speaks while the 2068 carries on. Not in
the card gate (`SD_FREE`).

- No `board.HAS_SPEECH` (v2): "No speech on this board", shown, Report F.
- The text after the word (`getArgs`, case kept) goes to
  `board.say`, which turns it into allophones (`speech.allophones`) and
  queues them (`tsbus.say`). Empty text stops speech at once and drops the
  queue: "Stopped".
- "Saying *n* sounds" (`SEND_MSG`, not shown unless verbose), 0 OK. If the
  1024-allophone queue filled: "Said the first *q* of *n* sounds" / "The
  rest didn't fit", 0 OK.
- A `[NAME]` that isn't an allophone: `BAD_ARG("SAY", name)` / "Not an SP0256
  allophone", Report A, nothing queued.
- `OSError` (speech didn't start at boot): "Speech is off" and the error,
  shown, Report F.

From BASIC the text is at most 23 characters: the ROM sends a `SAVE
"tpi:..."` name of up to 31 characters and raises Report C at run time for
32-255 ([../rom/exrom-driver.md](../rom/exrom-driver.md), the gate), so
longer text goes in several `tpi:say`s. The command's own length field is 16
bits; only machine code can send more.

There is no `CODE` form; the volume and the rate are `config.ini`'s
(`SPEECH_VOLUME`, `SPEECH_RATE`). `board_v3_hosttest.py` pins `board.say`;
the command from BASIC is untested *(unverified)*: it waits for the card in a
2068.

### `GREET(pre, cmd)`

`tpi:greet`: what the v3 card says at power-on, `config.ini`'s
`SPEECH_GREETING`. `TS2068_IO` says it only when the 2068 is starting its
own ROM: flash slot 1, the default DOCK, not a one-shot `tpi:boot`
([tspico-dispatch.md](tspico-dispatch.md#the-rom-and-bank-state-machines)).
Not in the card gate (`SD_FREE`). Off by default (David, 2026-10-13).

- No `board.HAS_SPEECH` (v2): "No speech on this board", shown, Report F.
- No argument: "Greeting: *text*", or "Greeting: off", shown, 0 OK.
- `off` (any case): saved as `""`.
- Any other text (`getArgs`, stripped, case kept) is said now with
  `board.say`, so it is heard and a `[NAME]` that isn't an allophone is
  caught: `BAD_ARG("GREET", name)` / "Not an SP0256 allophone", Report A,
  nothing saved. If speech didn't start (`OSError`), it is saved all the
  same.
- Saved as `SPEECH_GREETING` (`config.ini` read, changed, written back, as
  `MODEM`): "Greeting: *text*" or "Greeting: off", `SEND_MSG` (not shown),
  logged at 0, 0 OK.

From BASIC the greeting is limited by the ROM's 31-character `tpi:` name:
21 characters. `config.ini` takes a longer one. There is no `CODE`
form. `board_v3_hosttest.py` pins the answers and the saved key.

### `WIFI_HINT`

`'SAVE "tpi:wifi name,password"'`: the second line of `WIFI`'s "not on a
network" and its usage answer, and of `NET`'s "Not on WiFi".

### `WIFI(pre, cmd)`

`tpi:wifi`: whether the v3 card's ESP32 is on WiFi, and joining a network
([board.md](board.md#wifi_joinssid-password),
[docs/v3-wifi-archive-proposal.md](../../v3-wifi-archive-proposal.md)). In
`SD_FREE`: it needs no card.

- No `board.HAS_MODEM` (v2): "No WiFi on this board", shown, Report F.
- No argument: `board.wifi_status()`. An address: "WiFi: on, address
  *a.b.c.d*"; none: "WiFi: not on a network" / `WIFI_HINT`. Both shown,
  0 OK.
- `name,password`: split at the first comma, the name stripped (the
  password isn't: a space can be part of it). No comma or no name: "WIFI:
  Name and password needed" / `WIFI_HINT`, Report A, without echoing the
  argument (it holds the password). Otherwise `board.wifi_join`: "WiFi:
  joined *name*" / "Address *a.b.c.d*", shown, 0 OK, and logged at 0.
- A `board.WifiError` (no ESP32, can't join, a `"` in the name or
  password, the modem in a call): its text, shown, Report J, logged at 2.

The password is never logged or shown. The ROM's 31-character `tpi:` name
leaves `name,password` 22 characters; a longer one is joined with `ATW`
in Hayes mode (the user manual's F.2) or PicoTerm's WiFi menu, which save
it as Zimodem's default the same way (David's choice, 2026-11-08). There is no `CODE` form.
`wifi_net_hosttest.py` pins the answers.

### `NET(pre, cmd)`

`tpi:net`: the archive's tapes over WiFi, from the `tspico-2068-tapes`
item on archive.org (#401), whose formats `tools/sd-archive/tap_folder.py`
defines and [net.md](net.md) reads. Needs the card (not in `SD_FREE`).

- No `board.HAS_MODEM` (v2): "No WiFi on this board", shown, Report F.
- `CODE` other than none or `255,0`: `BAD_CODE`, Report A.
- Then `gc.collect()` and `from TS import net`: the module stays loaded,
  so it is made on a clean heap (memory.md rule 2).
- No argument: `NET_LIST` of `net.ROOT` (`TAP`), part 1: the categories.
- `..`: the folder above the last list's (`net.parent`); `more`: the last
  list's next part, or "NET: No more in this folder", Report Q. With no
  list yet, or after a `find`, both list the categories.
- `find word…`: `NET_FIND`. `update`: `NET_UPDATE`. A number: `NET_OPEN`.
- Anything else: `BAD_ARG("NET", arg)` / "a number, more, .., find word or
  update", Report A.
- A `board.WifiError` from any fetch: its text, shown, Report J, logged at
  2; "Not on WiFi" gets `WIFI_HINT` as its second line. It is raised only
  before an answer is sent.

One fetch per command keeps each inside the 2068's ~19.9 s wait
([flows/command.md](../flows/command.md)): on board 1 a cold first fetch
took 8–9 s, a warm one 5–7 s, the 46 KB full index 10–12 s. That is why a
two-part folder is listed one part per command (`more`). A download isn't
mounted (David, 2026-11-08): the answer says `MOVE TO "/net"` and the `LOAD`.
`wifi_net_hosttest.py` runs every form against a fake Zimodem.

### `NET_SHOW(net, title, rows, foot)`

The list `SEND_MSG2` pages, in `DIR CODE 2`'s colors: `title` on the blue
bar, then each entry numbered from 1 on a cyan chip with `net.row`'s text,
then `foot` if there is one. Not keyword-expanded: `net.row` has already
made it ASCII.

### `NET_LIST(net, folder, part)`

`board.wifi_get` of `net.part_url(folder, part)` into `board.BLOCK_BUF`,
decoded and read by `net.parse_part`, kept by `net.save_listing`, and
shown: the title "Net: /*folder*", with "  *part* of *parts*" for a folder
in parts, and the foot "Part *part* of *parts*: tpi:net more" while there
is a next one. Logged at 0. The index text (8 KB at most) is a copy of
the buffer, dropped before the list is built.

### `NET_OPEN(net, k, par1)`

Entry `k` (from 1) of the kept list: no list, "NET: No list yet" / `'SAVE
"tpi:net" first'`, Report Q; out of range, "NET: Number out of range
1-*n*", Report 6. A folder is listed (`NET_LIST`, part 1); a tape goes to
`NET_GET`.

### `NET_GET(net, e, par1)`

Downloads a tape to `net.SAVE_DIR` (`/sd/TAP/NET`) under its own name.

1. Over `len(board.BLOCK_BUF)` (49,160; 10 of the item's 2,300 tapes):
   with `board.PSRAM_HEAP` (a card with the PSRAM), a `bytearray(size)` of
   its own. Without it, or if that raises `MemoryError`: "NET: Too big for
   the card: *name*" / "*size* bytes, 49160 at most", Report 6, before
   anything is fetched (the size is in the list).
2. `SD_CALL(NET_EXISTS, dest)`: an SD error is answered as `SD_CALL` gives
   it.
3. `board.wifi_get` into that buffer, or `BLOCK_BUF` (it refuses a reply
   longer than the buffer).
4. The name there and no `CODE 255,0`: `SEND_MSG_PROMPT_YN('Replace
   "name" (y/N)?')`. The prompt is the answer (as `RM`): N is logged; Y
   writes it (`NET_WRITE`) and only the log hears how that went. The tape
   is already in RAM, so the write after the key is under a second.
5. Otherwise `NET_WRITE`, then "Saved /TAP/NET/*name*" / `MOVE TO "/net",
   LOAD "tpi:name", then` *how* (`net.how` of its status letter), not
   shown unless verbose; an error answered as `SD_CALL` gives it.

### `NET_EXISTS(dest)`

`(file_exists(dest), _1_OK)`, run by `SD_CALL` so an SD error comes back
as its message and status.

### `NET_WRITE(dest, buf, n)`

With the card active: makes `net.SAVE_DIR` if it isn't there, writes
`buf`'s first `n` bytes (`BLOCK_BUF`, or `NET_GET`'s own buffer for a tape
over 48K) to `dest` in one write (as SAVE writes a
block), and on an `OSError` removes the half-written file and re-raises.
Then `REFRESH_IF(net.SAVE_DIR)`, so a `tpi:dir` of `/TAP/NET` shows it.
Returns ("Saved /TAP/NET/*name*", OK).

### `NET_FETCH_FULL(net)`

The full index, `net.FULL + ".gz"` (46 KB), fetched into `BLOCK_BUF`,
then `SD_CALL(NET_INFLATE, net, n)`; its answer pair.

### `NET_INFLATE(net, n)`

With the card active: the `.gz` written to `net.FULL_PATH + ".gz"`,
then gunzipped (`deflate.DeflateIO`, `GZIP`, `net.FULL_WBITS`: a 4 KB
window) into `net.FULL_PATH` through a 512-byte view of `BLOCK_BUF`, and
the `.gz` removed. A file, not `io.BytesIO`: that would copy the 46 KB
onto the heap. The window is 4 KB because `DeflateIO` allocates it whole:
the default 32 KB failed with `MemoryError` under the running firmware
(the J of the 2026-11-08 hardware test), and `tap_folder.py` compresses
the index with the same window. A failed gunzip (any exception: memory, a
`.gz` made with a bigger window) is logged and removes the half-written
index, answering "NET: Can't unpack the index", Report F; the `.gz` goes
either way. Returns ("Index: *n* bytes", OK). `/sd/tspico-taps.txt` is
outside `/TAP`, so no listing shows it.

### `NET_FIND_MS`

13000 ms. The 2068 waits about 19.9 s for a `tpi:` answer; on board 1 the
index's fetch took about 10 s, the unpack 2.9 s and the search 2.9 s. A
first `find` that has spent longer than this on the index stops before
searching.

### `NET_FIND(net, words)`

`tpi:net find`. No words: "NET: find what?" / `'SAVE "tpi:net find
word"'`, Report A. If the card has no full index, `NET_FETCH_FULL` first
(so the first `find` is the slow one); if that took more than
`NET_FIND_MS`, the answer is "NET: Archive index downloaded" / `'Now SAVE
"tpi:net find words" again'`, shown, 0 OK, and the search waits for the
next `find`. Then `SD_CALL(NET_SEARCH, …)`;
the matches are kept as the list ("find *words*", one part) and logged.
None: "NET: Nothing found", shown, 0 OK. Otherwise `NET_SHOW` titled
"Net: find *words* (*n*)", with "*n* found, first 99 shown" past
`net.MAX_FIND`. The ROM's 31-character name leaves the words 18.

### `NET_SEARCH(net, words)`

With the card active: `net.find` over the open full index; `((rows, n),
OK)`.

### `NET_UPDATE(net)`

`tpi:net update`: `NET_FETCH_FULL`, answered "NET: Index: *n* bytes" (not
shown unless verbose), or its error.

### `AUTOMOUNT(pre, cmd)`

`tpi:automount`: the `.tap` mounted at power-on, `config.ini`'s
`AUTOMOUNT`, so the first `LOAD ""` loads it instead of the built-in menu;
a user's own menu program, say. Both boards. `AUTO_MOUNT` mounts it at
boot ([tspico-files.md](tspico-files.md#auto_mountname)). In `SD_FREE`:
showing and switching off need no card, and setting one looks for the file
through `SD_CALL` itself.

- No argument: "Auto-mount: *path*", or "Auto-mount: off", shown, 0 OK.
- `off` (any case): saved as `""`.
- A name or a path: `.tap` added if it doesn't end so (any case), then
  resolved from the current folder (`catalog.resolve(TSP.cur_path, …)`).
  With the card (`SD_CALL`), it must exist: "Not found: " and the name,
  Report F, nothing saved; a path out of the top folder is the same. No
  card: `SD_CALL`'s `NO_CARD_MSG`, Report J. Saved as its public path from
  the top folder (`catalog.public`, `/GAMES/menu.tap`), so it doesn't
  depend on the current folder at boot.
- Saved as `AUTOMOUNT`: "Auto-mount: *path*" or "Auto-mount: off",
  `SEND_MSG` (not shown), logged at 0, 0 OK.

It doesn't mount the file now and doesn't change the current folder. From
BASIC the name is limited by the ROM's 31-character `tpi:` name: 17
characters. There is no `CODE` form. `board_v3_hosttest.py` pins the
answers, the saved path and the card handling.

### `REW(pre, cmd)`

`tpi:rew`: as `FWD`, backwards — the same `CODE` table and messages ("No
.tap file mounted", "Can't REW. Already at start." when the pointer is on
block 0, "Moved back to block # i"), and the same chaining to `TAPDIR`.
By blocks: `tap_idx -= n`, clamped to 0. By files: the `n`-th header
block before the pointer, counting the pointer's own block if it is a
header; fewer found than asked, the last (earliest) found; none, block 0 —
or, if the pointer is on a header, it stays.
So `CODE 2,1` on a data block goes back to its own header, and on a
header to the header before it. Every answer but a bad `CODE` is 0 OK.

### `BAD_CODE(command, par1, par2)`

Returns `"COMMAND: Bad CODE a,b"`. The message every handler here gives
with Report A for a `CODE` it does not take. Callers: `DIR`, `PATH`,
`TAPDIR`, `APPEND`, `FWD` (as "FFW"), `GETLOG` (as "LOG"), `LOGLEVEL`,
`MEMDOCK` (as "DOCK"), `REW`, `RM`, `VERB_TOGGLE` (as "VERBOSE"), `ZX48`.

### `BAD_ARG(command, arg)`

Returns `"COMMAND: Bad argument: arg"`, for a word argument a handler does
not take (`APPEND`, `GETLOG`, `LOGLEVEL`, `VERB_TOGGLE`), Report A.

### `RM(pre, cmd)`

`tpi:rm name`: remove a file of any kind, or an empty folder. `name` is a
name in the current folder, a path (relative, or from `/`, the card's
`TAP` folder), or a number from the listing (`ResolveIndexName`;
[tspico-files.md](tspico-files.md#resolveindexnamename)).

1. No name: "RM: Filename required", Report A. A `CODE` other than none or
   `255,0`: `BAD_CODE`, A.
2. `SD_CALL(RM_CHECK, name)`: "file" or "dir", or a refusal with its
   status, which is sent (not shown) and logged. All the refusals come
   **before** the question, so the user is never asked about something
   that cannot be removed.
3. No `CODE`: `SEND_MSG_PROMPT_YN('Remove "name" (y/N)?')`. `Y`: 
   `SD_CALL(DISK_ERASE_ONE, name)` — the same removal as `ERASE`
   ([tspico-disk.md](tspico-disk.md#disk_erase_onearg)) — with the result
   only logged, since the question was the answer. That is why a folder
   that isn't empty is refused in step 2: `DISK_ERASE_ONE`'s own refusal
   would reach only the log, and the user would see 0 OK with the folder
   still there. Anything else: logged at 0, nothing removed.
4. `CODE 255,0`: the removal at once, and its message sent with its status.

A folder's name gets a `/` before `DISK_ERASE_ONE`, which removes only an
empty one; `RM_CHECK` has already refused any other ("RM: Directory not
empty", Q), so `DISK_ERASE_ONE`'s "Directory not empty" is only reached if
the folder filled between the check and the removal. `REMOVE_DIR`, the recursive removal
in the same file, is not used by `RM`. [`commands_hosttest.py`](../../../src/test/commands_hosttest.py)
pins all of this.

### `RM_CHECK(name)`

`RM`'s checks, run inside `SD_CALL` (the card is mounted). Returns
`("file", 1)`, `("dir", 1)` or `(message, status)`:

- `catalog.resolve` gives nothing (a path above the top) or the top
  itself: "RM: Not found: name", F;
- a folder that contains the current folder (`catalog.within`): "RM:
  Can't remove the current directory", Q;
- a folder with anything in it but `dirinfo.tap` (`os.ilistdir`, the name
  compared lower-cased): "RM: Directory not empty", Q. `dirinfo.tap` is
  the folder's listing tape (made by `LOAD "tpi:dirinfo.tap"` since #384, by
  older firmware on every listing), which `DISK_ERASE_ONE` deletes before its
  `rmdir`, so it doesn't count here either;
- not a file either: "RM: Not found", F;
- the mounted file (compared upper-cased): "RM: File is mounted;
  tpi:close it first", Q.

### `UNMOUNT(pre, cmd)`

`tpi:close`: "Unmounting file.", `SEND_MSG`, 0 OK, always; then
`FORGET_MOUNT()`: `TSP.f_name = ""`, the block table emptied, pointer and
offset 0, append off, `/TMP/temp.bin` and `/TMP/temp.tap` removed from the
flash ([tspico-files.md](tspico-files.md#forget_mount)). The answer goes
first, so the flash work happens while the 2068 carries on. With nothing
mounted it does the same, harmlessly. No card needed. After it,
`LOAD ""` serves the built-in "no file" tape (user manual §3.8). In ZX48
mode `SAVE "tpi:close"` is [`ZX_TPI`](tspico-dispatch.md#zx_tpi)'s, not this.

### `VERB_TOGGLE(pre, cmd)`

`tpi:verbose`: show or set `TSP.VERBOSE`, which makes `SEND_MSG` print its
messages ([tspico-messages.md](tspico-messages.md#send_msgmsg-msg1-st-forcedisplayfalse)).
None: "Verbose is enabled"/"disabled", shown. `CODE 1,n` or `on`/`off`
(a word forces `par1 = 1`; another word is `BAD_ARG`, A): set (any
non-zero `n` is on), "Verbose is now enabled"/"disabled", 0 OK, not
shown — but the new setting already applies, so turning it on shows the
message and turning it off does not. Another `CODE`: `BAD_CODE`, A. Not
saved: at power-on `VERBOSE` comes from `config.ini`.

### `ZX48(pre, cmd)`

`tpi:zx48`: switch the TS-Pico into ZX Spectrum mode. It sets
`TSP.zx48 = True` and answers; the switch itself happens after
`PROCESS_CMD` returns, when the dispatcher sees the flag and runs
`ZX48_IO(pre)` with this command's pre-header
([tspico-dispatch.md](tspico-dispatch.md#zx48_iopre); user manual ch 9;
[the flow](../flows/zx48.md)).

`CODE a,b`:

- `a` 0: the message is shown; 1: not shown (VERBOSE decides); above 1:
  `BAD_CODE`, Report A, and the mode is not entered.
- In cartridge dock mode (`TSP.dock_cart`) the mode is not entered either:
  ZX Spectrum mode runs the Spectrum ROM from the TS-Pico's dock.
  `DOCK_CART_MSG`, shown, Report Q.
- `b` 0: keep the current loader (`TSP.ZX_TAPE_COMPAT`, from `config.ini`
  at power-on); 1: the normal loader (`LOAD_ZX`); 2 or more: the
  compatible loader (`LOAD_ZX_C`, the whole tape in RAM). A `b` of 16384 or
  more is also its buffer size: `ZX48_IO` reads it from the same
  pre-header (default 52 100 bytes).

The message: "Changing TS-Pico to ZX48 mode.", the loader in use —
"(Normal tape loader)" or "(Compatible tape loader)", and the buffer size;
"tape load mode" until #486, which read as a second mode beside ZX48 mode
— then six lines on how to switch ROMs: `OUT 244,3` for the
Spectrum ROM; `OUT 244,0` then `OUT 14,14` to come back; and "Press TS
Reset after an OUT 244 if the new ROM does not start." (#486). An OUT 244
swaps the ROM under the one that is running; the new one normally starts
by itself (the web updater's steps rely on `OUT 244,3` doing so), and
*(inferred from the issue)* where it does not, the reset starts it. Each
line has its
own CR: the lines were once joined relying on each being exactly 32
characters, and two were not ("OUT 14,14to exit"). 0 OK.

`TSP.ZX_TAPE_COMPAT` set here lasts until power-off.

### `NOP(pre, cmd)`

`tpi:nop`: `MQ.put(0x01)`, `MQ_READY()`: 0 OK, whatever VERBOSE says, and
nothing else — the cheapest complete command, used to test that the link
works ("This is to test Ryan's new Commander", the table's comment). The
single-port version put `40h` (the continue flag) before the `01h`; a
`40h` in TX now would be read as data.

## The printer settings

The virtual printer itself — `PRT`, the `TextCapture` that collects
LPRINT/LLIST text, `PRINT_FLUSH`, `COPY_BMP` — is in
[printer.md](printer.md) and [tspico-dispatch.md](tspico-dispatch.md).
These five handlers change its settings. None is saved: all last until
power-off.

### `PRN_OPEN(pre, cmd)`

`tpi:opprint`: close any capture and start the next numbered file.
`PRINT_FLUSH()` writes out what is buffered; then, with the card,
`next_name(VLPRINT, "PRN", "TXT")` picks the next free
`/VLPRINT/PRNnnnn.TXT` and an empty file is created there; `prn_path`
holds it. Any error: `prn_path = None`, "Printer capture: SD error",
Report F, logged. The column and line counters are reset. "Printer
capture: /VLPRINT/PRNnnnn.TXT", 0 OK, not shown. Needs the card.

### `PRN_CLOSE(pre, cmd)`

`tpi:clprint`: `PRINT_FLUSH()`, then `prn_path = None` and the counters
reset; "Printer capture closed: …" or "No printer capture open", 0 OK.
The next character printed opens a new file. In the gate's list of
commands that need the card, because `PRINT_FLUSH` may write.

### `PRN_FLAG(pre, cmd)`

`tpi:autolf`, `tpi:noautolf`, `tpi:autopg`, `tpi:noautopg`: one handler
for four words. The word (`cmd[7:]` to its first space, upper-cased)
starting with `NO` means off; ending in `AUTOLF` sets `PRT.autolf` (ENTER
becomes CR LF instead of LF), otherwise `PRT.autopg` (a form feed every
`PRT.lines` lines). "Printer: CR+LF line ends on/off" or "Printer: paging
every n lines on/off", 0 OK, shown only with VERBOSE on. Until the next
power-on: `config.ini`'s `PRINTER_AUTOLF` and `PRINTER_AUTOPG` set them at
boot, and nothing here writes the file ([tspico-dispatch.md](tspico-dispatch.md#the-rom-and-bank-state-machines)).
With `PRT.lines` 0, AUTOPG adds no form feeds, the same as NOAUTOPG.

### `PRN_STYLE(pre, cmd)`

`tpi:prnstyle zmakebas` or `tpi:prnstyle plain` (any case): how captured LPRINT
and LLIST text is written, from the next character on (#525). Sets
`PRT.text.z` ([printer.md](printer.md#linetext)) and saves the word as
`config.ini`'s `PRINTER_STYLE`, so it survives a restart: unlike the page
size, it is a choice about what the files are for. "Printer style: …", 0 OK,
VERBOSE-only. No argument: the same message, forced. Anything else:
"PRNSTYLE: Bad argument: …", Report A, nothing changed. Works without the
card. Pinned by `printer_io_hosttest.py`.

### `PRN_SIZE(pre, cmd)`

`tpi:prnsz`: the page, `PRT.cols` (wrap column, 0 = never) and `PRT.lines`
(lines per page for AUTOPG). `CODE cols,lines`, or the words
`tpi:prnsz cols lines` (a comma works too; one number keeps the lines).
Both 0 (or no parameters): report only. A value outside 0–255 or a word
that is not a number: "Printer size: bad parameters", Report Q.
Otherwise "Printer size: c columns, l lines" and a second line "CR+LF
on/off, paging on/off" (paging shows off when AUTOPG is on but `lines` is
0), 0 OK. Asked with no parameters, the message is forced, so it shows with
VERBOSE off; a setting is VERBOSE-only, like other settings (#335). Note
that `CODE 0,0` cannot set "never wrap" with 0 lines; `CODE 0,n` can.
Until the next power-on: `config.ini`'s `PRINTER_SIZE` sets both at boot
(where `[0, 0]` is allowed), and nothing here writes the file (#457).

### `PRN_BMP(pre, cmd)`

`tpi:bmp`: the size of the picture `COPY` saves, `bmp_size`
([tspico-state.md](tspico-state.md#bmp_size)). `CODE x,y` with `x` in
`BMP_WIDTHS`, 256, 512, 1024, 2048 or 4096 (the larger for hi-res screens,
which are 512 wide), and `y` in `BMP_HEIGHTS`, 192, 384, 768 or 1536; `y = 1596` is taken as 1536,
"as printed in the manual". Anything else: "BMP size: use 256-4096 x
192-1536", Report Q. No parameters: report only, forced so it shows with
VERBOSE off (#335). "COPY picture: WxH", 0 OK. `x` and `y` are independent, so a stretched picture is allowed.
Until the next power-on: `config.ini`'s `PRINTER_BMP` sets `bmp_size` at
boot, checked against the same two tuples, and nothing here writes the
file (#457).

## Where the user manual and the code differ

None known. #182 brought the manual into line: `tpi:cd`'s Q for a full path
that does not exist, `tpi:boot`'s refusal of `CODE 0,s`, the 0 OK of
`tpi:ffw`/`tpi:rew` with nothing mounted, and `tpi:dock`'s swap message.

(#181 brought the code's own comments here into line: `SA_funct`'s keys
and `TAPDIR`'s `CODE 1,n` window.)
