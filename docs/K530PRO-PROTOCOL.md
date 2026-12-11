# Redragon K530 Pro — USB protocol notes

Board: Redragon K530 Pro (sticker `K530-YL&WT&GY-RGB-PRO`). Verified 2026-12-11
on hardware and against a USBPcap capture of the official Windows app
(`Redragon_K530RGB_Pro_Setup_V1.3_20221025.exe`). The captures themselves are not
published; `tools/usbpcap_hid.py` decodes captures like them.

Implemented in `redragon_kb/k530pro.py`.

## Identity

| Mode | USB ID | Name | bcdDevice |
|---|---|---|---|
| Wired | `258a:0049` | SINO WEALTH Gaming KB | 17.13 |
| 2.4 GHz dongle | `25a7:fa70` | Compx 2.4G Wireless Receiver | 03.91 |

Not the K617 dialect the upstream app speaks: report 6 is NKRO key input here,
not a settings page. Detect by the interface-1 report descriptor (`85 0a … 95 29`
and `85 0b … 96 7a 01`).

The vendor app cannot configure the board through the dongle ("Device is
disconnected"); the dongle's only vendor report (feature 6, 8 bytes) is static.
Configuration is wired-only; settings persist on the board and apply wirelessly.

## Wired: interface 1 feature reports (payload sizes, report id excluded)

| Report | Size | GET | SET | Meaning |
|---|---|---|---|---|
| `0x05` | 5 | stall | **never send** | shared with the Sinowealth ISP bootloader |
| `0x09` | 504 | ✓ | ✓ | keymap, 126 slots × 4 bytes |
| `0x0A` | 41 | ✓ | ✓ | lighting (applies live) |
| `0x0B` | 378 | stall | ✓ | per-key colours |
| `0x0C` | 1920 | ✓ | ✓ | macros, 10 × 64 events |

The vendor app's **Apply** sends: `SET 0A`, `SET 0B`, `GET 09`, `SET 09`. Live
changes send only `SET 0A` (or `SET 0B` while painting). Settings written by
`SET 0A` + the `09` round-trip survive unplug/replug (verified).

Slots are column-major on a 6×21 grid: `slot = row + 6·column`. The same number
is the per-key LED index (Esc 1, Tab 2, Caps 3, LShift 4, LCtrl 5, `1` 7, Q 8,
A 9, Z 10, … Space 35, Fn 59, Enter 81, RShift 82, RCtrl 83).

### Report 0x0A — lighting

| Byte | Meaning |
|---|---|
| 0 | effect; **written and read numbering differ** (table below) |
| 1 | the app always writes `01`; reads `09` after a `0x0B` write |
| 2 | speed 0–4 (0 slowest); **reads back as 4 − written** |
| 3 | brightness 0–5 |
| 4 | `08` = random colour, `00` = use bytes 5–7 |
| 5–7 | colour R, G, B |
| 8, 13 | `02`, `40`: unchanged by the app |

Effects (written id → name; the keyboard reports the "read" id):

| W | R | Name | | W | R | Name |
|---|---|---|---|---|---|---|
| 01 | 06 | Neon stream | | 0b | 0b | Stars twinkle |
| 02 | 08 | Rainbow roulette | | 0c | 11 | Interspersed to run |
| 03 | 0a | Retro snake | | 0d | 12 | Diagonal transformation |
| 04 | 0c | RGB diffusion | | 0e | 09 | Sine wave |
| 05 | 07 | Ripples shining | | 0f | 01 | Steady |
| 06 | 05 | Flash away | | 10 | 02 | Breathing |
| 07 | 0f | Rotating storm | | 11 | 04 | Shadow disappear |
| 08 | 0e | Marquee | | 12 | 03 | Neon |
| 09 | 0d | Rich and honored | | 13 | 13 | Per-key custom |
| 0a | 10 | Serpentine horse race | | 14 | 14 | Off |

`00` (read `00`) is an unnamed slow colour cycle; writing `15` also lands there.
The read numbering is the Fn-key cycle order.

### Report 0x0B — per-key colours

`[0x09, R×126, G×126, B×125]` — planar, indexed by slot; the last blue byte
(slot 125, no key) does not fit in the 378-byte report. Shown when the effect is
`0x13`. Interleaved RGB is ignored by the firmware.

### Report 0x09 — keymap

Entry `[type, modifiers, code, extra]`:

| type | meaning | fields |
|---|---|---|
| 0 | keystroke | modifiers = HID boot bits (LCtrl 01, LShift 02, LAlt 04, LWin 08, R* ×16); code = HID usage; all zero = disabled |
| 1 | multimedia | consumer usage, big-endian in code/extra (Play/Pause = `01 00 00 cd`) |
| 2 | macro | `[02, macro slot (0-based), mode, count]` — see 0x0C |

Fn is slot 59 (code `b0`). Factory map is embedded in `k530pro.py`. Saving a
macro assignment also zeroed slot 0 (unused on the 60% board).

### Report 0x0C — macros

Decoded from two captures (macros m1–m3 and macro_ab); the
encoder in `k530pro.py` reproduces all four byte-for-byte.

- 10 slots × 192 bytes; a slot holds up to 64 events of 3 bytes:
  `[released << 7 | delay-after-event in 10 ms (0–127), kind, code]`.
  kind `00` → code is a HID usage; kind `f0` → code is a modifier bit
  (LShift `02`, …). An all-zero event ends the macro.
- Max delay between two events 1270 ms. The vendor "Insert delay" just raises
  the previous event's delay (m1's trailing 500 ms → last byte `b2`).
- Keymap entry for a macro key: `[02, slot, mode, count]`; mode `01` = repeat
  `count` times (1–255), mode `04` = repeat while held (count 0).
- `GET 0C` returns all zeros even with macros stored (verified): the board
  cannot report its macros, so a configurator must remember what it wrote.
- The app stores only macros assigned to keys, filling slots in key-slot order
  (`[` 68 → slot 0, `]` 74 → slot 1, `\` 80 → slot 2). Order: `SET 0C`,
  `GET 09`, `SET 09`.

Examples: m3 (Shift down, 204 ms, A down, 46 ms, A up, 204 ms, Shift up) =
`14 f0 02  04 00 04  94 00 04  80 f0 02`.
