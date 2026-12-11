"""Decode HID traffic from a USBPcap .pcapng capture (Windows, Wireshark+USBPcap).

Usage:
    python3 -I usbpcap_hid.py FILE.pcapng [--devices] [--vidpid 258a:0049] [--all]

--devices   list devices seen (from injected/observed device descriptors)
--vidpid    only show traffic for this device (default: every device that
            gets HID class requests or interrupt OUT data)
--all       also show IN interrupt traffic (key presses; noisy)

Output, one line per transfer:
    time  if:bus.dev  KIND  details  payload-hex
KIND is SET_FEATURE / GET_FEATURE / SET_OUTPUT / GET_INPUT / INT_OUT / INT_IN.
No third-party modules needed.
"""
import struct
import sys
from collections import defaultdict

LINKTYPE_USBPCAP = 249
REPORT_TYPES = {1: "INPUT", 2: "OUTPUT", 3: "FEATURE"}


def read_pcapng(path):
    """Yield (iface, timestamp_seconds, packet_bytes) for USBPcap packets."""
    data = open(path, "rb").read()
    magic = data[:4]
    if magic in (b"\xd4\xc3\xb2\xa1", b"\xa1\xb2\xc3\xd4", b"\x4d\x3c\xb2\xa1", b"\xa1\xb2\x3c\x4d"):
        # classic libpcap: 24-byte header, 16-byte record headers
        e = "<" if magic[0] in (0xD4, 0x4D) else ">"
        nano = magic in (b"\x4d\x3c\xb2\xa1", b"\xa1\xb2\x3c\x4d")
        if struct.unpack_from(e + "I", data, 20)[0] != LINKTYPE_USBPCAP:
            return
        pos = 24
        while pos + 16 <= len(data):
            sec, frac, cap, _orig = struct.unpack_from(e + "IIII", data, pos)
            yield 0, sec + frac / (1e9 if nano else 1e6), data[pos + 16:pos + 16 + cap]
            pos += 16 + cap
        return
    pos, endian, ifaces = 0, "<", []
    while pos + 12 <= len(data):
        btype = struct.unpack_from(endian + "I", data, pos)[0]
        if btype == 0x0A0D0D0A:  # section header: endianness from byte-order magic
            magic = data[pos + 8:pos + 12]
            endian = "<" if magic == b"\x4d\x3c\x2b\x1a" else ">"
            ifaces = []
        blen = struct.unpack_from(endian + "I", data, pos + 4)[0]
        if blen < 12 or pos + blen > len(data):
            break
        body = data[pos + 8:pos + blen - 4]
        if btype == 1:  # interface description
            ifaces.append(struct.unpack_from(endian + "H", body, 0)[0])
        elif btype == 6:  # enhanced packet
            iface, th, tl, cap, _orig = struct.unpack_from(endian + "IIIII", body, 0)
            if iface < len(ifaces) and ifaces[iface] == LINKTYPE_USBPCAP:
                yield iface, ((th << 32) | tl) / 1e6, body[20:20 + cap]
        pos += blen


def parse_usbpcap(pkt):
    hlen, irp, status, func, info, bus, dev, ep, xfer, dlen = struct.unpack_from(
        "<HQIHBHHBBI", pkt, 0)
    stage = pkt[27] if xfer == 2 and hlen >= 28 else None
    return {"hlen": hlen, "irp": irp, "status": status, "func": func,
            "from_dev": bool(info & 1), "bus": bus, "dev": dev, "ep": ep,
            "xfer": xfer, "stage": stage, "data": pkt[hlen:hlen + dlen]}


def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return 1
    path = args[0]
    want = None
    if "--vidpid" in args:
        v, p = args[args.index("--vidpid") + 1].split(":")
        want = (int(v, 16), int(p, 16))
    show_in = "--all" in args

    packets = [(i, t, parse_usbpcap(p)) for i, t, p in read_pcapng(path)]
    if not packets:
        print("no USBPcap packets found")
        return 1
    t0 = packets[0][1]

    # Device identity from device descriptors (18 bytes, bDescriptorType 1).
    ident = {}
    for i, _t, u in packets:
        d = u["data"]
        if len(d) >= 18 and d[0] == 18 and d[1] == 1:
            ident[(i, u["bus"], u["dev"])] = struct.unpack_from("<HH", d, 8)

    if "--devices" in args:
        for k, (v, p) in sorted(ident.items()):
            print(f"if{k[0]} bus{k[1]} dev{k[2]}: {v:04x}:{p:04x}")
        return 0

    pending = {}  # irp -> setup packet for control transfers
    counts = defaultdict(int)
    for i, t, u in packets:
        key = (i, u["bus"], u["dev"])
        if want and ident.get(key) != want:
            continue
        ts = f"{t - t0:9.3f}"
        where = f"if{i}:{u['bus']}.{u['dev']}"
        d = u["data"]
        if u["xfer"] == 2:  # control
            # USBPcap stages: 0 setup (OUT data follows the 8 setup bytes), 1 data, 2 status, 3 complete.
            if u["stage"] == 0 and len(d) >= 8:
                pending[u["irp"]] = d[:8]
                bm, req, wval, widx, wlen = struct.unpack_from("<BBHHH", d, 0)
                if bm == 0x21 and req == 0x09 and len(d) > 8:
                    kind = f"SET_{REPORT_TYPES.get(wval >> 8, wval >> 8)}"
                    payload = d[8:]
                else:
                    continue
            elif u["from_dev"] and d and u["irp"] in pending:
                bm, req, wval, widx, wlen = struct.unpack_from("<BBHHH", pending[u["irp"]], 0)
                if not (bm == 0xA1 and req == 0x01):
                    continue
                kind = f"GET_{REPORT_TYPES.get(wval >> 8, wval >> 8)}"
                payload = d
            else:
                continue
            counts[kind] += 1
            print(f"{ts} {where} {kind:<11} id=0x{wval & 0xFF:02x} if={widx} len={len(payload)}  {payload.hex(' ')}")
        elif u["xfer"] == 1:  # interrupt
            if not d:
                continue
            out = not (u["ep"] & 0x80)
            if out:
                kind = "INT_OUT"
            elif show_in:
                kind = "INT_IN"
            else:
                continue
            counts[kind] += 1
            print(f"{ts} {where} {kind:<11} ep=0x{u['ep']:02x} len={len(d)}  {d.hex(' ')}")
    print("# counts:", dict(counts), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
