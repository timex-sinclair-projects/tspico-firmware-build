/*
 * TS-Pico Web Updater — application glue.
 *
 * One guided run takes a TS-Pico from whatever it has (1.1, 1.5, 2.x, or a
 * blank/wiped Pico) to the chosen build:
 *
 *   1. Connect   Web Serial -> raw REPL; read the installed version.
 *   2. BOOTSEL   machine.bootloader(), then the bootloader over WebUSB
 *                (PICOBOOT) or, failing that, the RPI-RP2 drive (File System
 *                Access API). See flasher.js.
 *   3. Wipe      erase all 2 MB (WebUSB) or write flash_nuke.uf2 (drive).
 *   4. ROM       every v2 board: write upgrade.uf2, reboot, and
 *                follow its "UPG {json}" lines while the user runs the updater
 *                on the 2068 (OUT 244,3, LOAD ""). Then back to BOOTSEL.
 *   5. Firmware  write firmware.uf2 and reboot.
 *   6. Files     Web Serial again: main.py, config.ini, words.txt, assets/,
 *                verify, reboot.
 *   7. Modem     the v3 card only: Zimodem on its ESP32-C3, checked over the
 *                raw REPL and, if missing or older, written through the
 *                card's relay (tsbus.esp_relay) with espflash.js.
 *
 * Two pages share this file, each for one board (<body data-board>):
 * index.html the TS-Pico 2.x (RP2040), v3/index.html the v3 card (RP2350B).
 * A board that isn't the page's is refused, with a link to its page
 * (#other-board). The v3 page sits one level down, so it fetches the
 * channel from one level up (BASE).
 *
 * Everything is fetched same-origin from the release/ channel directory,
 * built by build-payload.sh and published by pages.yml. ?channel=main loads
 * the main/ one instead (for testing a build before it's released); the page
 * offers no choice.
 *
 * There are no options for the erase and the ROM update: a v2 board always
 * gets both (the firmware needs its matching ROM), the v3 card never does.
 */

import { WebSerial } from './vendor/transports.js'
import { MpRawMode } from './vendor/rawmode.js'
import { sizeFmt, splitPath, setReporter } from './vendor/utils.js'
import { UsbBootsel, DriveBootsel, sleep } from './flasher.js'
import { EspRomLoader, RawSerialIO } from './espflash.js'
import { uf2Flat, stageImage, goImage, verifyImage } from './serialinstall.js'

// ---------------------------------------------------------------------------
// DOM helpers
// ---------------------------------------------------------------------------
const $ = (id) => document.getElementById(id)
const show = (el, on = true) => { el.hidden = !on }
const enable = (el, on = true) => { el.disabled = !on }

function log(msg, kind = '') {
    const line = document.createElement('div')
    line.className = 'log-line' + (kind ? ' log-' + kind : '')
    line.textContent = `[${new Date().toLocaleTimeString()}] ${msg}`
    const out = $('log')
    out.appendChild(line)
    out.scrollTop = out.scrollHeight
}

setReporter((title, err) => log(`${title}: ${err && err.message ? err.message : err}`, 'warn'))

// ---------------------------------------------------------------------------
// State
// ---------------------------------------------------------------------------
// The serial route installs the UF2s over Web Serial with no BOOTSEL
// (serialinstall.js). A Windows browser can't reach the boot ROM, so on
// Windows it is the page's way in; ?via=serial asks for it on any computer
// and ?via=exe gives Windows the updater program's card back. v2 (RP2040) only.
const VIA = new URLSearchParams(location.search).get('via')
const VIA_SERIAL = document.body.dataset.board !== 'v3' && (VIA === 'serial' ||
    (VIA === null && detectOS() === 'windows' && typeof navigator.serial !== 'undefined'))
// ?via=drive: always write through the RPI-RP2 drive, never WebUSB -- to test
// that route, or when WebUSB half-works on a machine.
const DRIVE_ONLY = VIA === 'drive'
const PAGE_BOARD = document.body.dataset.board === 'v3' ? 'v3' : 'v2'
const BASE = PAGE_BOARD === 'v3' ? '../' : ''
const PICO_VID = 0x2E8A
const ROM_BLOCKS = { 1: 128, 0: 64 }        // updater.asm: slot 1 is 32K, slot 0 the low 16K
const ROM_FAIL = {
    1: 'The updater got no answer from the TS-Pico.',
    2: 'The flash can\'t be written: fit the P10 jumper, then type LOAD "" on the 2068 again.',
    3: 'The data kept arriving wrong. Type LOAD "" on the 2068 to try again.',
    4: 'A flash write didn\'t take. Type LOAD "" on the 2068 to try again.',
}

let channel = new URLSearchParams(location.search).get('channel') === 'main' ? 'main' : 'release'
let manifest = null
let serial = null        // WebSerial transport, open
let raw = null           // MpRawMode, while in the raw REPL
let boot = null          // UsbBootsel | DriveBootsel, while the Pico is in BOOTSEL
let installed = null     // { fw, ver, from1x, mp } once read
let board = PAGE_BOARD   // 'v2' (RP2040: the TS-Pico 2.x) or 'v3' (RP2350B: the v3 card): the page's
let otherBoard = false   // the connected board is the other kind: this page won't install it
let running = false

// ---------------------------------------------------------------------------
// Stages: each <li class="stage" id="st-..."> has .msg, .actions and a
// progress bar. The run marks them active/done/skipped/error as it goes.
// ---------------------------------------------------------------------------
const STAGES = ['connect', 'bootsel', 'wipe', 'rom', 'firmware', 'files', 'modem']

function stage(name) { return $('st-' + name) }

function setStage(name, state, msg) {
    const el = stage(name)
    if (!el) return                         // a stage this page doesn't have (v3: wipe, rom; v2: modem)
    el.dataset.state = state
    if (msg !== undefined) el.querySelector('.msg').textContent = msg
    if (state !== 'active') {
        el.querySelector('.actions').replaceChildren()
        show(el.querySelector('.progress'), false)
    }
}

function stageMsg(name, msg) {
    if (!stage(name)) return
    stage(name).querySelector('.msg').textContent = msg
}

function stageProgress(name, frac) {
    if (!stage(name)) return
    const bar = stage(name).querySelector('.progress')
    show(bar, true)
    bar.firstElementChild.style.width = Math.round(Math.min(1, frac) * 100) + '%'
}

/** Show buttons in a stage and wait for one. Resolves with the chosen value
 *  inside the click's user activation, so the caller may open a browser
 *  picker (WebUSB, Web Serial, directory) straight away. */
function ask(name, choices) {
    const box = stage(name).querySelector('.actions')
    return new Promise((resolve) => {
        box.replaceChildren(...choices.map((c, i) => {
            const b = document.createElement('button')
            b.textContent = c.label
            if (i === 0) b.className = 'primary'
            b.addEventListener('click', () => { box.replaceChildren(); resolve(c.value) })
            return b
        }))
    })
}

class Stop extends Error {}                 // the user chose to stop; not a failure

// ---------------------------------------------------------------------------
// Channel + manifest
// ---------------------------------------------------------------------------
async function fetchManifest(ch) {
    const resp = await fetch(`${BASE}${ch}/manifest.json`, { cache: 'no-store' })
    if (!resp.ok) throw new Error('HTTP ' + resp.status)
    return await resp.json()
}

async function loadChannel(ch) {
    try {
        manifest = await fetchManifest(ch)
    } catch (err) {
        manifest = null
        log(`Could not load ${ch}/manifest.json: ${err.message}`, 'error')
        $('latest-version').textContent = 'unavailable'
        refreshPlan()
        return
    }
    const m = manifest
    const total = m.files.reduce((n, f) => n + (f.size || 0), 0)
    $('latest-version').textContent = `${m.fw_version || '?'}` +
        (m.rom_version ? ` (TS-2068 ROM ${m.rom_version})` : '')
    const src = $('latest-source')
    src.textContent = m.tag || ''
    if (m.source_url) src.href = m.source_url; else src.removeAttribute('href')
    $('payload-summary').textContent = `${m.files.length} files, ${sizeFmt(total)}` +
        (m.uf2 ? '' : ' — no firmware image in this channel')

    setLink('dl-uf2', m.uf2 && `${BASE}${ch}/${m.uf2}`)
    setLink('dl-uf2-zip', m.uf2_zip && `${BASE}${ch}/${m.uf2_zip}`)
    setLink('dl-upgrade', m.upgrade_uf2 && `${BASE}${ch}/${m.upgrade_uf2}`)
    setLink('dl-uf2-v3', m.v3 && m.v3.uf2 && `${BASE}${ch}/${m.v3.uf2}`)
    setLink('sdcard-link', m.sdcard && m.sdcard.path && `${BASE}${ch}/${m.sdcard.path}`)
    $('sdcard-note').textContent = m.sdcard ? `(${m.sdcard.files} files, ${sizeFmt(m.sdcard.size)})` : ''
    log(`Loaded ${ch} channel: firmware ${m.fw_version || '?'} (${m.tag}), ${m.files.length} files` +
        (PAGE_BOARD === 'v3' ? (m.v3 ? ', v3 firmware included.' : ', nothing for the v3 card.')
        : m.upgrade_uf2 ? ', ROM updater included.' : ', no ROM updater.'))
    refreshPlan()
}

function setLink(id, href) {
    const a = $(id)
    if (!a) return                          // a link this page doesn't have
    if (href) { a.href = href; a.classList.remove('disabled') }
    else { a.removeAttribute('href'); a.classList.add('disabled') }
}

// ---------------------------------------------------------------------------
// The plan: what the run will do, from the options and what we know
// ---------------------------------------------------------------------------
function majorOf(v) {
    const n = parseFloat(String(v))
    return Number.isFinite(n) ? n : null
}

// "2.1.2" -> [2, 1]: the major.minor that firmware and ROM share from 2.0 on.
function verOf(v) {
    const m = /^(\d+)\.(\d+)/.exec(String(v || ''))
    return m ? [Number(m[1]), Number(m[2])] : null
}

// The v3 card (RP2350B) installs differently: no wipe (its ROM slots are
// files on the same flash as the firmware) and no ROM update (the slots are
// written as files). docs/v3-slots-proposal.md, and the web updater's v3 plan.
const isV3 = () => board === 'v3'

function refreshPlan() {
    const m = manifest
    const v3 = isV3()
    const hint = $('plan-hint')
    let problem = ''
    if (otherBoard) problem = PAGE_BOARD === 'v2' ? 'This page doesn’t install the v3 card.'
        : 'This page installs only the v3 card.'
    else if (!m) problem = 'No payload loaded.'
    else if (v3 && !m.v3) problem = 'This release has nothing for the v3 card.'
    else if (!v3 && !m.uf2) problem = 'This release has no firmware image. Use “Do it by hand”.'
    else if (!v3 && !m.upgrade_uf2) problem = 'This release has no ROM updater (upgrade.uf2).'
    enable($('btn-start'), !problem && !running)

    hint.className = 'hint'
    if (problem) {
        hint.classList.add('warn'); hint.textContent = problem
    } else {
        hint.textContent = planText()
    }
    show(hint, true)
    // Only stages that haven't run yet follow the board and the modem option.
    const plan = (name, on, off) => {
        if (stage(name) && ['pending', 'skipped', undefined].includes(stage(name).dataset.state)) {
            setStage(name, on ? 'pending' : 'skipped', on ? '' : off)
        }
    }
    plan('rom', !v3, 'Not on the v3 card: its ROMs are slot files, copied with the files.')
    const zim = m && m.v3 && m.v3.zimodem
    if ($('opt-modem')) {
        show($('opt-modem-row'), v3 && !!zim)
        enable($('opt-modem'), !running)
    }
    plan('modem', wantModem(),
        !v3 ? 'Only on the v3 card.' : !zim ? 'This release has no modem firmware.' : 'Not this time.')
    plan('wipe', !v3, 'Never on the v3 card: it would erase your ROM slots.')
}

function planText() {
    if (isV3()) {
        return `Start will install firmware ${manifest.fw_version} for the v3 card, then copy its ` +
            'files and its ROM slots. Slots 0 and 1 (the Spectrum and TS-Pico ROMs) are always ' +
            'replaced; your own ROMs and cartridges in the other slots are kept. Nothing is erased. ' +
            (wantModem() ? `Then it checks the modem module and installs Zimodem ${manifest.v3.zimodem.version || ''} ` +
                'if it’s missing or older. ' : '') +
            'Keep the USB cable connected throughout.'
    }
    const steps = ['erase the Pico', 'update the TS-2068 ROM (you’ll type two commands on the 2068)',
        `install firmware ${manifest.fw_version}`, 'copy its files']
    return 'Start will ' + steps.join(', then ') + '. Keep the USB cable connected throughout.'
}

/** The board in front of us, from the REPL or the boot ROM. False when it
 *  isn't the page's: the run is refused and #other-board links its page. */
function foundBoard(b) {
    otherBoard = b !== PAGE_BOARD
    if ($('other-board')) show($('other-board'), otherBoard)
    if (b === 'v3') log('This is a TS-Pico v3 card (RP2350B).')
    if (otherBoard) {
        log(PAGE_BOARD === 'v2' ? 'This page installs the TS-Pico 2.x. Use the v3 card’s updater (v3/).'
            : 'This page installs the v3 card. Use the main updater (../) for a TS-Pico 2.x.', 'warn')
    }
    refreshPlan()
    return !otherBoard
}

// ---------------------------------------------------------------------------
// Serial: connect, raw REPL, reconnect after a reboot
// ---------------------------------------------------------------------------
async function openSerial(port) {
    const t = new WebSerial()
    t.port = port
    const pi = port.getInfo()
    t.info = { vid: (pi.usbVendorId || 0).toString(16), pid: (pi.usbProductId || 0).toString(16) }
    await t.connect()
    t.onDisconnect(() => {
        if (serial === t) {
            serial = null
            raw = null
            log('Serial port closed (the Pico rebooted or was unplugged).')
            if (!running) showConnected(false)
        }
    })
    return t
}

async function closeSerial() {
    const t = serial
    serial = null
    raw = null
    if (t) { try { await t.disconnect() } catch (_e) { /* gone */ } }
}

/** Wait for a Pico running MicroPython to show up on a serial port we
 *  already have permission for (Chrome remembers it across reboots), and
 *  open it. Asks for a click only if there's none. */
async function reconnectSerial(name, ms = 30000) {
    const end = Date.now() + ms
    stageMsg(name, 'Waiting for the Pico to come back on USB…')
    while (Date.now() < end) {
        const ports = (await navigator.serial.getPorts())
            .filter((p) => p.getInfo().usbVendorId === PICO_VID)
        for (const p of ports) {
            try {
                serial = await openSerial(p)
                log('Serial reconnected.')
                return serial
            } catch (_e) { /* still enumerating, or not ours */ }
        }
        await sleep(700)
    }
    stageMsg(name, 'Click Connect and pick the Pico (“Board in FS mode” / “USB Serial Device”).')
    await ask(name, [{ label: 'Connect to TS-Pico', value: true }])
    serial = new WebSerial()
    await serial.requestAccess()
    const t = await openSerial(serial.port)
    serial = t
    return serial
}

/** After si_go: the copier runs with interrupts off, but the RP2040's USB
 *  hardware keeps NAKing, so the port stays listed (and opens) for the whole
 *  10-20 s copy. Reconnecting then would catch the old firmware mid-copy;
 *  wait for the watchdog reset to take the port away first. */
async function waitSerialGone(name, ms) {
    const end = Date.now() + ms
    while (Date.now() < end) {
        const ports = (await navigator.serial.getPorts())
            .filter((p) => p.getInfo().usbVendorId === PICO_VID && p.connected !== false)
        if (!ports.length) return
        await sleep(300)
    }
    throw new Error('the Pico never reset after the copy. Unplug it, hold BOOTSEL, plug it in, and install the firmware by hand.')
}

async function enterRaw() {
    if (raw) return raw
    raw = await MpRawMode.begin(serial)      // Ctrl-C the firmware, Ctrl-A raw REPL
    return raw
}

/** Run code that resets the board: no reply will come. */
async function execNoReply(code) {
    await enterRaw()
    try {
        await raw.port.readUntil('>', 1000).catch(() => {})
        await raw.port.write(code)
        await raw.port.write('\x04')
        await sleep(400)
    } catch (_e) { /* expected: the port drops */ }
    await closeSerial()
}

async function readInstalled() {
    const info = await raw.getDeviceInfo()
    log(`Device: ${info.machine} — ${info.version}`)
    if (!/rp2|pico/i.test(info.machine + ' ' + info.sysname)) {
        log('Warning: this does not look like an RP2040/Pico.', 'warn')
    }
    // "TS-Pico v3 with RP2350" on the v3 card; "... with RP2040" on a Pico.
    foundBoard(/RP2350/i.test(info.machine) ? 'v3' : 'v2')
    // The running firmware's own FW_VERSION (2.0 on) wins: Ctrl-C leaves its
    // module loaded, and config.ini can hold a stale one (a 2.0 board may
    // still say "1.00"). 1.x has no such constant, so fall back to
    // config.ini: 1.5 wrote FW_VERSION there, 1.1's has none.
    let code = ''
    try {
        code = (await raw.exec("import sys\nm=sys.modules.get('TS.tspico') or sys.modules.get('dev_tspico')\n" +
            "print(getattr(m,'FW_VERSION','') if m else '')")).trim()
    } catch (_e) { /* no firmware module */ }
    let cfg = null
    try { cfg = JSON.parse(new TextDecoder().decode(await raw.readFile('/config.ini'))) } catch (_e) { /* none */ }
    let fw, major
    // config.ini's FW_VERSION is only a guess (1.5 wrote it; a board can
    // keep a stale one), so only the running module's version counts as known.
    let known = false
    if (code) {
        known = true
        fw = code
        major = majorOf(code)
    } else if (cfg) {
        fw = cfg.FW_VERSION || '1.1 (no version in config.ini)'
        major = majorOf(cfg.FW_VERSION || '1.1')
    } else {
        fw = 'unknown (no firmware running, no config.ini)'
        major = null
    }
    return { fw, ver: known ? verOf(code) : null, from1x: major !== null && major < 2, mp: info.release || null }
}

async function connect() {
    enable($('btn-connect'), false)
    try {
        // A Pico port this site already has permission for needs no picker.
        const known = (await navigator.serial.getPorts())
            .filter((p) => p.getInfo().usbVendorId === PICO_VID)
        let port
        if (known.length === 1) {
            port = known[0]
            setStage('connect', 'active', 'Opening the TS-Pico’s serial port…')
        } else {
            setStage('connect', 'active', 'Pick the TS-Pico in the browser’s port list…')
            const t = new WebSerial()
            await t.requestAccess()
            port = t.port
        }
        try {
            serial = await openSerial(port)
        } catch (_e) {
            await sleep(1500)               // just rebooted, or another tab just let go
            serial = await openSerial(port)
        }
        stageMsg('connect', 'Stopping the firmware and reading its version…')
        await enterRaw()
        installed = await readInstalled()
        $('installed-version').textContent = installed.fw
        setStage('connect', otherBoard ? 'error' : 'done', otherBoard
            ? `Connected, but this board isn’t one this page installs (installed: ${installed.fw}).`
            : `Connected. Installed: ${installed.fw}.`)
        showConnected(true)
    } catch (err) {
        log('Connect failed: ' + err.message, 'error')
        setStage('connect', 'error', 'Couldn’t connect. Close any other program using the Pico ' +
            '(Thonny, another tab) and try again — or, if it won’t connect at all, put it in BOOTSEL ' +
            'mode by hand (below) and press Start.')
        await closeSerial()
    } finally {
        enable($('btn-connect'), !serial)
        refreshPlan()
    }
}

function showConnected(on) {
    $('btn-connect').textContent = on ? 'Connected' : 'Connect to TS-Pico'
    enable($('btn-connect'), !on && !running)
}

// ---------------------------------------------------------------------------
// BOOTSEL
// ---------------------------------------------------------------------------
async function enterBootsel() {
    setStage('bootsel', 'active', '')
    if (serial) {
        stageMsg('bootsel', 'Rebooting the Pico into BOOTSEL mode…')
        log('machine.bootloader()')
        await execNoReply('import machine\nmachine.bootloader()')
    }
    boot = await getBootsel('bootsel')
    setStage('bootsel', 'done', `In BOOTSEL mode — using ${boot.describe()}.`)
}

/** A handle on the Pico's bootloader: the same kind as last time if we had
 *  one (no picker needed), else WebUSB, else the drive. */
async function getBootsel(name) {
    if (boot && boot.kind === 'usb') {
        const b = await UsbBootsel.find(20000)
        if (b) return b
    }
    if (boot && boot.kind === 'drive') {
        stageMsg(name, 'Waiting for the boot drive (RPI-RP2, or RP2350 on the v3 card)…')
        if (await boot.waitPresent(20000)) return boot
    }
    if (UsbBootsel.supported() && !DRIVE_ONLY) {
        const b = await UsbBootsel.find(3000)
        if (b) return b
    }
    // First time: needs a click for the browser's picker.
    return await pickBootsel(name)
}

async function pickBootsel(name) {
    const usb = UsbBootsel.supported() && !DRIVE_ONLY
    const drive = DriveBootsel.supported()
    for (;;) {
        const choices = []
        if (usb) choices.push({ label: 'Allow USB access', value: 'usb' })
        if (drive) choices.push({ label: 'Use the boot drive', value: 'drive' })
        choices.push({ label: 'Stop', value: 'stop' })
        stageMsg(name, usb
            ? 'The Pico is in BOOTSEL mode. Click “Allow USB access” and pick “' +
              (PAGE_BOARD === 'v3' ? 'RP2350 Boot' : 'RP2 Boot') + '” in the list.'
            : 'The Pico is in BOOTSEL mode. Click “Use the boot drive”. Chrome then asks you to ' +
              '“select where this site can save changes”: choose the RPI-RP2 drive itself (RP2350 on ' +
              'the v3 card) — on a Mac ' +
              'under Locations, on Windows under This PC — not a folder, click Select, and allow editing.')
        const how = await ask(name, choices)
        if (how === 'stop') throw new Stop()
        try {
            if (how === 'usb') {
                const b = await UsbBootsel.request()
                log(`Using ${b.describe()}.`)
                return b
            }
            const d = await DriveBootsel.pick()
            log(`Using ${d.describe()}.`)
            return d
        } catch (err) {
            if (err.name === 'NotFoundError' || err.name === 'AbortError') {
                log('Nothing picked.', 'warn')
                continue
            }
            log(`${how === 'usb' ? 'USB' : 'Drive'} access failed: ${err.message}`, 'error')
            if (how === 'usb') {
                log('On Windows the Pico’s bootloader has no WebUSB driver unless you ' +
                    'installed WinUSB for “RP2 Boot” (Zadig). On Linux it needs picotool’s ' +
                    'udev rule. The RPI-RP2 drive works everywhere — use that.', 'warn')
            }
        }
    }
}

async function fetchBytes(path) {
    const resp = await fetch(path, { cache: 'no-store' })
    if (!resp.ok) throw new Error(`${path}: HTTP ${resp.status}`)
    return new Uint8Array(await resp.arrayBuffer())
}

async function writeImage(name, path, label) {
    setStage(name, 'active', `Downloading ${label}…`)
    const bytes = await fetchBytes(path)
    stageMsg(name, `Writing ${label} (${sizeFmt(bytes.length)}) via ${boot.describe()}…`)
    await boot.writeUf2(bytes, path.split('/').pop(), (f) => stageProgress(name, f))
    log(`Wrote ${label}.`, 'ok')
}

/** ?via=serial: install a UF2 through the running MicroPython (serialinstall.js),
 *  then reconnect and check flash against the image. Leaves the port open in
 *  the raw REPL of the new image. */
async function serialImage(name, path, label) {
    setStage(name, 'active', `Downloading ${label}…`)
    const img = uf2Flat(await fetchBytes(path), path.split('/').pop())
    if (!serial) await reconnectSerial(name)
    await enterRaw()
    stageMsg(name, `Sending ${label} (${sizeFmt(img.length)}) over USB serial…`)
    const t0 = Date.now()
    await stageImage(raw, img, (f) => stageProgress(name, 0.85 * f), BASE)
    log(`Sent ${label} in ${((Date.now() - t0) / 1000).toFixed(1)} s; the Pico read it back intact.`)
    stageMsg(name, 'Copying it into place. The Pico disconnects for up to half a minute: leave it plugged in.')
    await goImage(raw, img.length)
    await closeSerial()
    await waitSerialGone(name, 90000)
    await reconnectSerial(name, 30000)
    await enterRaw()
    stageMsg(name, 'Checking what was written…')
    await verifyImage(raw, img, BASE)
    stageProgress(name, 1)
    log(`Installed ${label} and checked it (SHA-256).`, 'ok')
}

// ---------------------------------------------------------------------------
// The TS-2068 ROM update, driven from the 2068 and watched over serial
// ---------------------------------------------------------------------------
async function romUpdate() {
    if (VIA_SERIAL) {
        await serialImage('rom', `${BASE}${channel}/${manifest.upgrade_uf2}`, 'the ROM updater')
        await restartFirmware()             // the hash check stopped it; run its main.py again
        await sleep(1000)
    } else {
        await writeImage('rom', `${BASE}${channel}/${manifest.upgrade_uf2}`, 'the ROM updater')
        await boot.reboot()
    }
    await reconnectSerial('rom')

    const box = $('rom-steps')
    show(box, true)
    stage('rom').querySelector('.msg').after(box)
    stageMsg('rom', 'Now on the TS-2068 (the TS-Pico stays plugged into it and into USB):')
    stageProgress('rom', 0)

    let slot1Done = false
    let writing = false                     // the updater is running: never interrupt the Pico now
    let lastEvent = Date.now()
    let resolveDone, rejectDone
    const done = new Promise((res, rej) => { resolveDone = res; rejectDone = rej })
    const status = (text, kind = '') => {
        const s = $('rom-status')
        s.textContent = text
        s.className = 'hint ' + kind
    }
    status('Waiting for LOAD "" on the 2068…')

    const fmt = (ev) => Object.entries(ev).map(([k, v]) => `${k}=${v}`).join(' ')
    let phase = 1
    const onUpg = (ev) => {
        lastEvent = Date.now()
        if (ev.event !== 'status' || ev.code !== 'W') log('2068: ' + fmt(ev))
        switch (ev.event) {
            case 'waiting': status('Waiting for LOAD "" on the 2068…'); break
            case 'sdcard':                  // the card holds data bit 2 (upgrade.sd_free)
                if (ev.state === 'held') status('The SD card is holding one of the TS-Pico’s data lines. ' +
                    'Take the SD card out of the TS-Pico: the update carries on by itself.', 'warn')
                else status('Waiting for LOAD "" on the 2068…')
                break
            case 'tape':
                writing = false
                status(ev.note ? 'The updater stopped; the tape rewound. Type LOAD "" again.'
                    : 'Loading the updater from the TS-Pico…')
                break
            case 'ignored': status('That went to the TS-2068 ROM, not the Spectrum ROM. ' +
                'Type OUT 244,3 first, then LOAD "".', 'warn'); break
            case 'updater':
                writing = true
                withdraw()                  // continuing now would interrupt it
                status('The updater is running. Don’t turn anything off.')
                break
            case 'status':
                if (ev.code === 'P') {
                    phase = ev.arg
                    status(phase === 1 ? 'Writing the TS-2068 ROM (slot 1)…' : 'Writing the ZX Spectrum ROM (slot 0)…')
                } else if (ev.code === 'W') {
                    const before = phase === 1 ? 0 : ROM_BLOCKS[1]
                    stageProgress('rom', (before + ev.arg + 1) / (ROM_BLOCKS[1] + ROM_BLOCKS[0]))
                } else if (ev.code === 'V') {
                    if (phase === 1) slot1Done = true
                    log(`Slot ${phase} verified.`, 'ok')
                } else if (ev.code === 'D') {
                    writing = false
                    stageProgress('rom', 1)
                    status('Both ROMs written and verified. The 2068 says DONE.', 'ok')
                    resolveDone('done')
                } else if (ev.code === 'X') {
                    writing = false
                    status((ROM_FAIL[ev.arg] || `The update failed (reason ${ev.arg}).`) +
                        (slot1Done ? ' (The TS-2068 ROM is already new; you can also continue without the ZX ROM.)' : ''),
                    'warn')
                }
                break
        }
    }

    let buf = ''
    serial.onReceive((data) => {
        buf += data
        let nl
        while ((nl = buf.indexOf('\n')) >= 0) {
            const line = buf.slice(0, nl).trim()
            buf = buf.slice(nl + 1)
            if (!line.startsWith('UPG ')) continue
            let ev
            try { ev = JSON.parse(line.slice(4)) } catch (_e) { continue }
            onUpg(ev)
        }
    })

    // An escape hatch for when the serial events don't arrive but the 2068
    // shows DONE -- offered only while the updater isn't writing, because
    // continuing interrupts the Pico, and the updater needs it until DONE.
    let offered = false
    const withdraw = () => {
        stage('rom').querySelector('.actions').replaceChildren()
        offered = false
    }
    const watch = setInterval(() => {
        if (!serial) {
            rejectDone(new Error('The Pico disconnected during the ROM update. Plug it back in and press ' +
                'Start again: the update runs again from the start, ROM included.'))
            return
        }
        if (!offered && !writing && Date.now() - lastEvent > 45000) {
            offered = true
            ask('rom', [
                { label: 'The 2068 says DONE — continue', value: 'done' },
                { label: 'Stop', value: 'stop' },
            ]).then(resolveDone)
        }
    }, 1000)

    let how
    try { how = await done } finally { clearInterval(watch) }
    serial.onReceive(() => {})
    show(box, false)
    if (how === 'stop') throw new Stop()
    setStage('rom', 'done', slot1Done || how === 'done' ? 'TS-2068 ROM updated.' : 'Done.')

    // Back to BOOTSEL for the real firmware -- a hard reset of the Pico, so with
    // the 2068 off: a reset while the 2068 runs leaves the SD card unreadable
    // until it loses power, and the ROM chip is live under a running 2068.
    stageMsg('firmware', 'Switch the TS-2068 off now. The USB cable keeps the Pico powered, and ' +
        'the Pico is about to restart.')
    if (await ask('firmware', [
        { label: 'The 2068 is off — continue', value: 'go' },
        { label: 'Stop', value: 'stop' },
    ]) === 'stop') throw new Stop()
    if (VIA_SERIAL) return                  // the firmware goes in over serial too
    stageMsg('firmware', 'Rebooting the Pico into BOOTSEL mode…')
    await execNoReply('import machine\nmachine.bootloader()')
    boot = await getBootsel('firmware')
}

/** Restart the TS-Pico firmware: out of the raw REPL (Ctrl-B), then a soft
 *  reset (Ctrl-D) from the friendly one, which runs main.py. A soft reset
 *  inside the raw REPL comes back to the raw REPL, and the firmware never
 *  starts. */
async function restartFirmware() {
    try {
        await raw.port.readUntil('>', 1000).catch(() => {})
        await raw.port.write('\x02')
        await sleep(200)
        await raw.port.write('\x04')
        await sleep(400)
    } catch (_e) { /* the port may drop */ }
    await closeSerial()
}

// ---------------------------------------------------------------------------
// The v3 card's modem: Zimodem on the ESP32-C3
// ---------------------------------------------------------------------------
const wantModem = () => isV3() && !!(manifest && manifest.v3 && manifest.v3.zimodem) &&
    !!$('opt-modem') && $('opt-modem').checked

/** Python for the card: the modem off, the ESP32 restarted into Zimodem, and
 *  the version ATI reports ("4.0.3"), or "-" if nothing answers like Zimodem.
 *  Every read is by the clock into one 2 KB buffer, never a bare u.read(): an
 *  ESP32-C3 with nothing flashed prints "invalid header" without a pause, so a
 *  bare read never ends and runs the Pico out of memory (a new card's first
 *  run). The same text as ESP_PROBE in windows-updater/core.py. */
const ESP_PROBE = `import tsbus, time
from machine import UART, Pin
from TS import board
tsbus.modem(False)
u = UART(0, 115200, tx=Pin(44), rx=Pin(45), timeout=0, rxbuf=2048)
board.esp_boot(False)
buf = bytearray(2048)
mv = memoryview(buf)
junk = bytearray(256)
def rd(ms):
    n = 0
    t = time.ticks_ms()
    while time.ticks_diff(time.ticks_ms(), t) < ms:
        r = u.readinto(mv[n:] if n < len(buf) else junk)
        if not r:
            time.sleep_ms(5)
        elif n < len(buf):
            n += r
    return bytes(mv[:n])
rd(3000)
u.write(b'\\rATI\\r')
b = rd(800)
u.deinit()
i = b.find(b'Firmware v')
print(b[i + 10:b.find(b'\\r', i)].decode() if i >= 0 else '-')`

/** Python for the card: the ESP32 into its ROM loader and USB joined to its
 *  UART until the page has been quiet for 4 s (tsbus.esp_relay). Ctrl-C off
 *  meanwhile: 03h is just data. */
const ESP_RELAY = `import tsbus, time, micropython
from TS import board
tsbus.modem(False)
board.esp_boot(True)
time.sleep_ms(300)
micropython.kbd_intr(-1)
try:
    r = tsbus.esp_relay(60000, 4000)
finally:
    micropython.kbd_intr(3)
    board.esp_boot(False)
print('RELAY', r)`

async function espVersion() {
    await enterRaw()
    return (await raw.exec(ESP_PROBE, 15000)).trim()
}

async function installModem() {
    const z = manifest.v3.zimodem
    setStage('modem', 'active', '')
    await reconnectSerial('modem', 45000)
    stageMsg('modem', 'Checking the modem module…')
    const have = await espVersion()
    log(have === '-' ? 'The modem module has no Zimodem.' : `The modem module has Zimodem ${have}.`)
    if (have !== '-' && z.version && verCmp(have, z.version) >= 0) {
        await restartFirmware()
        setStage('modem', 'done', `Zimodem ${have} is already installed.`)
        return
    }
    stageMsg('modem', `Downloading Zimodem ${z.version || ''}…`)
    const image = new Uint8Array(await fetchBytes(`${BASE}${channel}/${z.file}`))

    // Start the relay (it runs until the page goes quiet), then take the port
    // back raw: the usual transport decodes text, which would mangle the
    // loader's replies.
    stageMsg('modem', 'Starting the modem module’s loader…')
    await raw.port.readUntil('>', 2000)       // the prompt after the probe
    await raw.port.write(ESP_RELAY)
    await raw.port.write('\x04')
    const ok = await raw.port.readExactly(2, 5000)
    if (ok !== 'OK') throw new Error(`the card didn't start the relay (${ok})`)
    const port = serial.port
    await closeSerial()
    const io = new RawSerialIO(port)
    await io.open()
    try {
        const esp = new EspRomLoader(io)
        await esp.sync()
        await esp.attach()
        stageMsg('modem', `Writing Zimodem ${z.version || ''} (${sizeFmt(image.length)})…`)
        const r = await esp.flash(image, 0, (f) => stageProgress('modem', f))
        log(`  ✓ zimodem: ${sizeFmt(image.length)}, ${r.blocks} blocks, MD5 ${r.md5} verified`, 'ok')
    } finally {
        await io.close()
    }

    // The relay ends 4 s after the page's last byte; then check Zimodem starts.
    stageMsg('modem', 'Checking it starts…')
    await sleep(5500)
    serial = await openSerial(port)
    await serial.write('\x02')                // out of the raw REPL the relay ran in
    await sleep(300)
    const now = await espVersion()
    if (now === '-') throw new Error('Zimodem was written but doesn’t answer')
    await restartFirmware()
    setStage('modem', 'done', `Zimodem ${now} installed and checked.`)
}

// ---------------------------------------------------------------------------
// Files: upload, verify, reboot
// ---------------------------------------------------------------------------
/** Python that removes a folder and everything in it, if it exists: a /TS
 *  folder left on the flash shadows the frozen modules and stops the firmware
 *  starting. A v2 board is wiped instead; a v3 card is never wiped. */
const RMTREE = `import os
def _rm(p):
 try:
  m = os.stat(p)[0]
 except OSError:
  return 0
 if m & 0x4000:
  for n in os.listdir(p):
   _rm(p + '/' + n)
  os.rmdir(p)
 else:
  os.remove(p)
 return 1
print(_rm('/TS'))`

/** The v3 card's slot files: 0 and 1 always (our ROMs, new with each
 *  release), the others only where the card has no such file, so a ROM or
 *  cartridge the user put in a slot is never overwritten. */
async function uploadSlots(onDevice) {
    const slots = (manifest.v3 && manifest.v3.slots) || []
    await raw.makePath('/slots')
    const todo = slots.filter((s) => s.always || !onDevice.has('/' + s.path))
    for (const s of slots) {
        if (!todo.includes(s)) log(`  · ${s.path}: already on the card, kept`)
    }
    for (let i = 0; i < todo.length; i++) {
        const s = todo[i]
        stageMsg('files', `Writing ROM slot ${s.slot} (${i + 1}/${todo.length})…`)
        const data = await fetchBytes(`${BASE}${channel}/${s.file}`)
        await raw.writeFile('/' + s.path, data, 1024)        // 32K: bigger chunks than the default 128
        log(`  ✓ ${s.path} (${sizeFmt(data.byteLength)})`, 'ok')
    }
    return todo.length
}

async function uploadFiles() {
    setStage('files', 'active', '')
    await reconnectSerial('files', 45000)    // first boot after a wipe formats the filesystem
    stageMsg('files', 'Entering the REPL…')
    await enterRaw()
    // rawmode.writeFile writes '.viper.tmp' in the current directory and then
    // renames it into place. The firmware may have left that directory on the
    // SD card (/sd/...), and a rename from there to the flash crosses
    // filesystems: EPERM (the v3 card, 2026-10-10). Start from the flash's root.
    await raw.exec("import os\nos.chdir('/')")

    let slotsDone = 0
    if (isV3()) {
        stageMsg('files', 'Checking for stray files…')
        if ((await raw.exec(RMTREE)).trim() === '1') log('Removed a stray /TS folder.', 'warn')
        const onDevice = new Map()
        flatten(await raw.walkFs(), onDevice)
        slotsDone = await uploadSlots(onDevice)
    }

    const files = manifest.files
    const totalBytes = files.reduce((n, f) => n + (f.size || 0), 0)
    let doneBytes = 0
    for (let i = 0; i < files.length; i++) {
        const f = files[i]
        stageMsg('files', `Writing ${f.path} (${i + 1}/${files.length})…`)
        const data = await fetchBytes(`${BASE}${channel}/pico/${f.path}`)
        const [dir] = splitPath('/' + f.path)
        if (dir) await raw.makePath('/' + dir)
        await raw.writeFile('/' + f.path, data)
        log(`  ✓ ${f.path} (${sizeFmt(data.byteLength)})`, 'ok')
        doneBytes += f.size || 0
        stageProgress('files', totalBytes ? doneBytes / totalBytes : (i + 1) / files.length)
    }

    stageMsg('files', 'Verifying…')
    const bad = await verifyFiles()
    if (bad) throw new Error(`${bad} file(s) didn’t verify — see the log`)

    stageMsg('files', 'Restarting the firmware…')
    await execNoReply('import machine\nmachine.reset()')
    setStage('files', 'done', `All ${files.length} files` + (isV3() ? ` and ${slotsDone} ROM slot(s)` : '') +
        ' written and verified. The Pico restarted.')
}

async function verifyFiles() {
    const onDevice = new Map()
    flatten(await raw.walkFs(), onDevice)
    let bad = 0
    const want = manifest.files.slice()
    if (isV3()) want.push(...((manifest.v3 && manifest.v3.slots) || []))     // kept ones are 32K too
    for (const f of want) {
        const got = onDevice.get('/' + f.path)
        if (got === undefined) { log(`  ✗ missing: ${f.path}`, 'error'); bad++ }
        else if (got !== f.size) { log(`  ✗ size mismatch: ${f.path} (device ${got}, expected ${f.size})`, 'error'); bad++ }
    }
    if (!bad) log(`Verify passed: ${manifest.files.length} files` +
        (want.length > manifest.files.length ? ` and ${want.length - manifest.files.length} ROM slots` : '') + ' match.', 'ok')
    return bad
}

function flatten(nodes, map) {
    for (const n of nodes) {
        if ('content' in n) flatten(n.content, map)
        else map.set(n.path, n.size)
    }
}

// ---------------------------------------------------------------------------
// The run
// ---------------------------------------------------------------------------
/** "1.29.0" -> [1, 29, 0]; compare two such. */
function verCmp(a, b) {
    // Four parts: our Zimodem builds are 4.0.3.1 and on (esp32/zimodem/build.sh)
    const pa = String(a).split('.').map(Number), pb = String(b).split('.').map(Number)
    for (let i = 0; i < 4; i++) {
        const d = (pa[i] || 0) - (pb[i] || 0)
        if (d) return d
    }
    return 0
}

/** The MicroPython release in a UF2 ("1.20.0"), or null: for a channel whose
 *  manifest predates mp_version. The version string sits in the image; UF2
 *  blocks carry 256 bytes each, so join their payloads before searching. */
function uf2MicroPython(bytes) {
    const n = Math.floor(bytes.length / 512)
    const pay = new Uint8Array(n * 256)
    for (let i = 0; i < n; i++) pay.set(bytes.subarray(i * 512 + 32, i * 512 + 32 + 256), i * 256)
    const text = new TextDecoder('latin1').decode(pay)
    const m = /MicroPython v(\d+\.\d+\.\d+)/.exec(text)
    return m ? m[1] : null
}

/** Before installing an older MicroPython than the Pico runs: say what
 *  happens and ask. A newer MicroPython (v1.29, from firmware 2.x on main)
 *  writes the Pico's filesystem in a format an older one (v1.20, the 2.1
 *  release and before) can't read, and the older one's first boot then
 *  formats the flash. The files step writes this channel's files back, but
 *  anything else -- the activity log, files the user added -- is gone, and
 *  "keep what's on the Pico" can't be honoured. */
async function downgradeOk(wipe) {
    if (!installed || !installed.mp) return true
    let target = isV3() ? manifest.v3.mp_version : manifest.mp_version
    if (!target) {
        const uf2 = isV3() ? manifest.v3.uf2 : manifest.uf2
        try { target = uf2MicroPython(await fetchBytes(`${BASE}${channel}/${uf2}`)) } catch (_e) { target = null }
    }
    if (!target || verCmp(target, installed.mp) >= 0) return true
    log(`MicroPython downgrade: the Pico has v${installed.mp}, this firmware is built on v${target}.`, 'warn')
    return confirm(`This Pico runs MicroPython v${installed.mp}; firmware ${manifest.fw_version} is ` +
        `built on v${target}, an older one. That older MicroPython can't read the newer one's ` +
        `filesystem, so its first boot erases the Pico's files — the activity log and anything ` +
        `you added included. The updater then writes this firmware's own files again.` +
        (wipe ? '' : '\n\n“Keep what’s on the Pico” can’t be honoured for this install.') +
        '\n\nContinue?')
}

async function start() {
    if (running || !manifest) return
    if (isV3() ? !manifest.v3 : !manifest.uf2) return
    let wipe = !isV3()
    let rom = !isV3()
    if (VIA_SERIAL && !serial) {
        alert('Connect to the TS-Pico first: this installs over its serial port.')
        return
    }
    if (VIA_SERIAL && !confirm('This installs over the USB cable, with no BOOTSEL button. Switch the ' +
        'TS-2068 off now (the USB cable keeps the Pico powered). If it stops partway, the ' +
        'TS-Pico Updater program or “Do it by hand” below still recover the Pico.')) return
    if (!serial && !confirm('The Pico isn’t connected over serial. Continue only if it’s already ' +
        'in BOOTSEL mode (the RPI-RP2 drive is showing). Otherwise click Cancel and Connect first.')) return
    if (wipe && !confirm('This erases everything on the Pico — firmware and files — and installs ' +
        `firmware ${manifest.fw_version}. Nothing on the TS-2068, SD card or EXROM is touched` +
        ', except that the TS-2068 ROM is updated.\n\nContinue?')) return
    if (!(await downgradeOk(wipe))) return

    running = true
    setRunning(true)
    let current = 'bootsel'
    try {
        if (!VIA_SERIAL) await enterBootsel()
        // A board put in BOOTSEL by hand wasn't known until now.
        if (!VIA_SERIAL && !foundBoard(boot.chip === 'RP2350' ? 'v3' : 'v2')) {
            throw new Error(PAGE_BOARD === 'v2' ? 'this is a v3 card: use the v3 card’s updater'
                : 'this is a TS-Pico 2.x board: use the main updater')
        }

        if (wipe && VIA_SERIAL) {
            // Each install over serial erases the filesystem itself (selfinstall.py).
            setStage('bootsel', 'done', 'Not needed: installing over USB serial.')
            setStage('wipe', 'done', 'Done as part of each install over serial.')
        } else if (wipe) {
            current = 'wipe'
            setStage('wipe', 'active', 'Erasing the Pico’s flash…')
            if (boot.kind === 'usb') {
                await boot.wipe((f) => stageProgress('wipe', f))
            } else {
                await boot.wipe(await fetchBytes('flash_nuke.uf2'), (f) => stageProgress('wipe', f))
            }
            setStage('wipe', 'done', 'Erased.')
            log('Flash erased.', 'ok')
        }

        if (rom) {
            current = 'rom'
            await romUpdate()
        }

        current = 'firmware'
        if (isV3()) {
            await writeImage('firmware', `${BASE}${channel}/${manifest.v3.uf2}`, `firmware ${manifest.fw_version} for the v3 card`)
        } else if (VIA_SERIAL) {
            await serialImage('firmware', `${BASE}${channel}/${manifest.uf2}`, `firmware ${manifest.fw_version}`)
            // Out of the raw REPL (Ctrl-B): the files step's connect Ctrl-Cs
            // and waits for a '>>> ' that the raw REPL never prints.
            await raw.end()
            await closeSerial()             // the files step reconnects
        } else {
            await writeImage('firmware', `${BASE}${channel}/${manifest.uf2}`, `firmware ${manifest.fw_version}`)
        }
        if (!VIA_SERIAL) await boot.reboot()
        setStage('firmware', 'done', `Firmware ${manifest.fw_version} installed.`)

        current = 'files'
        await uploadFiles()

        if (wantModem()) {
            current = 'modem'
            await installModem()
        }

        $('installed-version').textContent = manifest.fw_version
        log('All done.', 'ok')
        show($('done'), true)
    } catch (err) {
        if (err instanceof Stop) {
            setStage(current, 'error', 'Stopped.')
            log('Stopped.', 'warn')
        } else {
            setStage(current, 'error', err.message)
            log(`${current}: ${err.message}`, 'error')
            log('You can press Start again: every step can be repeated, and a Pico stuck in ' +
                'BOOTSEL mode is always recoverable.', 'warn')
        }
        if (boot && boot.close) await boot.close()
    } finally {
        running = false
        setRunning(false)
    }
}

function setRunning(on) {
    enable($('btn-start'), !on)
    showConnected(!!serial)
    if (on) {
        show($('done'), false)
        for (const s of STAGES) {
            if (s !== 'connect') setStage(s, 'pending', '')
        }
    }
    refreshPlan()
}

// The software library lives in the archive.org item its tapes came from
// (tools/sd-archive/publish.py). Its downloads send no CORS header, so the
// page only links them; the metadata API does, so the note shows the zip's
// current size and date.
async function libraryNote() {
    const name = decodeURIComponent($('library-link').href.split('/').pop())
    try {
        const r = await fetch('https://archive.org/metadata/timex-sinclair-software-archive/files')
        const f = (await r.json()).result.find((x) => x.name === name)
        if (f) {
            $('library-note').textContent = `(${sizeFmt(+f.size)}, ` +
                `${new Date(f.mtime * 1000).toISOString().slice(0, 10)})`
        }
    } catch (_e) { /* the links work without it */ }
}

// ---------------------------------------------------------------------------
// Step 1: which computer
// ---------------------------------------------------------------------------
/** 'windows', 'browser' (macOS, Linux, ChromeOS) or null when unsure. */
function detectOS() {
    const p = (navigator.userAgentData && navigator.userAgentData.platform) ||
        navigator.platform || navigator.userAgent || ''
    if (/win/i.test(p)) return 'windows'
    if (/mac|linux|cros|chrome os/i.test(p)) return 'browser'
    return null
}

/** Show the path for os ('windows' or 'browser'), and the parts both share. */
function chooseOS(os, scroll) {
    $('os-windows').setAttribute('aria-pressed', String(os === 'windows'))
    $('os-mac').setAttribute('aria-pressed', String(os === 'browser'))
    show($('path-windows'), os === 'windows')
    show($('path-browser'), os === 'browser')
    show($('log-panel'), os === 'browser' && typeof navigator.serial !== 'undefined')
    show($('path-common'), true)
    if (scroll) $(os === 'windows' ? 'path-windows' : 'path-browser').scrollIntoView({ behavior: 'smooth' })
}

// ---------------------------------------------------------------------------
async function init() {
    libraryNote()
    // Step 1: the user picks the computer, and the page shows that path.
    // On an RP2040, Windows can't open RP2 Boot over WebUSB (no WinUSB
    // without Zadig) and the drive picker won't take RPI-RP2. The detected
    // computer is only marked, not chosen.
    const detected = detectOS()
    if (detected) $(detected === 'windows' ? 'os-windows' : 'os-mac').classList.add('detected')
    // The serial route needs no boot ROM, so on the 2.x page Windows runs in
    // the page too (passed on Windows 2026-12-08, and from 1.1 on 2026-12-09)
    // and index.html's Windows card says so on every computer; the updater
    // program stays a link away, for a Pico with no firmware to talk to.
    // The v3 card's RP2350 boot ROM makes Windows bind WinUSB by itself, so
    // there the usual WebUSB route runs on Windows (passed 2026-12-16) and
    // v3/index.html says the same. ?via=exe puts the program's card back.
    if (VIA === 'exe') {
        $('os-windows').dataset.os = 'windows'
        $('os-windows').querySelector('.sub').textContent = 'Download the TS-Pico Updater program'
        $('os-lead').textContent = 'Windows needs a small updater program. On a Mac the update runs right in this page.'
    }
    for (const id of ['os-windows', 'os-mac']) {
        $(id).addEventListener('click', () => {
            chooseOS($(id).dataset.os, true)
            $('os-windows').setAttribute('aria-pressed', String(id === 'os-windows'))
            $('os-mac').setAttribute('aria-pressed', String(id === 'os-mac'))
        })
    }
    $('win-anyway').addEventListener('click', (e) => {
        e.preventDefault()
        chooseOS('browser', true)
    })
    // Without WebSerial the browser path can't run, but the channel still
    // loads: the by-hand and SD card downloads work in any browser.
    if (typeof navigator.serial === 'undefined') {
        show($('unsupported'), true)
        show($('main'), false)
    } else {
        $('btn-connect').addEventListener('click', connect)
        $('btn-start').addEventListener('click', start)
        if ($('opt-modem')) $('opt-modem').addEventListener('change', refreshPlan)
        const how = []
        if (UsbBootsel.supported() && !DRIVE_ONLY) how.push('USB (WebUSB)')
        if (DriveBootsel.supported()) how.push(PAGE_BOARD === 'v3' ? 'the RP2350 drive' : 'the RPI-RP2 drive')
        if (VIA_SERIAL) how.unshift('USB serial, no BOOTSEL')
        log(`This browser can write firmware via ${how.join(' or ') || 'nothing (use Do it by hand)'}.`)
    }
    await loadChannel(channel)
}

init()
