/*
 * TS-Pico Web Updater — a UF2 installed over Web Serial, with no BOOTSEL.
 * PROTOTYPE, RP2040 (the TS-Pico 2.x) only, behind ?via=serial.
 *
 * On Windows the page can't reach the RP2040's boot ROM: WebUSB needs WinUSB,
 * which Windows never binds to "RP2 Boot", and Chrome won't hand a page the
 * RPI-RP2 drive's root. The MicroPython serial port is a plain CDC device
 * Windows drives itself, so here the running MicroPython installs the image:
 *
 *   stageImage   selfinstall.py into the raw REPL; si_recv(n) takes the
 *                flat image 4K at a time (an ack per block) into the top of
 *                flash and reports the SHA-256 of what it read back, which
 *                must match ours.
 *   goImage      si_go(n): a copier in RAM writes it over offset 0, erases the
 *                filesystem and resets. No reply; the port drops.
 *   verifyImage  after the reboot: selfinstall.py again, si_sum(n), the hash of
 *                flash 0..n, which must match too.
 *
 * selfinstall.py says how the copier works and why it's safe to run. The same
 * protocol from a shell: tools/serial-install.py.
 */

import { checkUf2 } from './flasher.js'
import { uf2ToFlashBuffer } from './vendor/picoflash/uf2.js'

const XIP = 0x10000000
const SECTOR = 4096
let source = null

/** The UF2 as one image from flash offset 0, 0xFF in any gap, padded to a
 *  whole sector. RP2040 images only. */
export function uf2Flat(bytes, name) {
    checkUf2(bytes, name, 'RP2040')
    const { address, data } = uf2ToFlashBuffer(bytes)
    if (address !== XIP) throw new Error(`${name} doesn't start at the start of flash`)
    const n = Math.ceil(data.length / SECTOR) * SECTOR
    const img = new Uint8Array(n).fill(0xFF)
    img.set(data)
    return img
}

async function sha256(u8) {
    const d = new Uint8Array(await crypto.subtle.digest('SHA-256', u8))
    return Array.from(d, (b) => b.toString(16).padStart(2, '0')).join('')
}

async function selfinstall(base) {
    if (!source) {
        const r = await fetch(`${base}selfinstall.py`, { cache: 'no-store' })
        if (!r.ok) throw new Error(`selfinstall.py: HTTP ${r.status}`)
        source = await r.text()
    }
    return source
}

/** Send the image into the staging area. `raw` is an MpRawMode, in the raw
 *  REPL. Throws unless the Pico read back exactly what we sent; nothing at
 *  offset 0 has changed yet if it does. */
export async function stageImage(raw, img, progress = () => {}, base = '') {
    await raw.exec(await selfinstall(base), 15000)
    const info = (await raw.exec('si_info()')).trim()
    if (!/RP2040/.test(info)) throw new Error(`not an RP2040 (${info})`)
    const p = raw.port
    await p.readUntil('>', 2000)
    await p.write(`si_recv(${img.length})`)
    await p.write('\x04')
    const ok = await p.readExactly(2, 5000)
    if (ok !== 'OK') throw new Error(`raw REPL: ${ok}`)
    await p.readUntil('R', 20000)
    const blocks = img.length / SECTOR
    for (let i = 0; i < blocks; i++) {
        await p.writeBytes(img.subarray(i * SECTOR, (i + 1) * SECTOR))
        await p.readUntil('K', 20000)
        progress((i + 1) / blocks)
    }
    const out = (await p.readUntil('\x04', 20000)).slice(0, -1)
    const err = (await p.readUntil('\x04', 5000)).slice(0, -1)
    if (err) throw new Error(err)
    const got = out.split('S ').pop().trim()
    if (got !== await sha256(img)) {
        throw new Error('the Pico read back a different image; nothing was installed. Try again.')
    }
    return info
}

/** Copy the staged image into place and reset. No reply comes: the caller
 *  closes the port and waits for the Pico to come back (about 10-20 s). */
export async function goImage(raw, n) {
    const p = raw.port
    await p.readUntil('>', 2000)
    await p.write(`si_go(${n})`)
    await p.write('\x04')
    await p.readExactly(2, 5000).catch(() => {})
}

/** After the reboot: flash 0..n must hash to the image's SHA-256. */
export async function verifyImage(raw, img, base = '') {
    await raw.exec(await selfinstall(base), 15000)
    const got = (await raw.exec(`si_sum(${img.length})`, 60000)).split('S ').pop().trim()
    if (got !== await sha256(img)) throw new Error('the installed image does not match (hash check after the reboot)')
}
