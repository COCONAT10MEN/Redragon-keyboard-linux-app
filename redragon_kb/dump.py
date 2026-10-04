"""Read-only dump of the lighting pages (for protocol verification)."""
import sys

from .hidraw import Keyboard


def hexdump(buf):
    for i in range(0, len(buf), 32):
        row = buf[i:i + 32]
        if any(row) or i == 0:
            print(f"  {i:04x}: {row.hex(' ')}")


def main():
    with Keyboard() as kb:
        print("device", kb.path)
        for name, cmd, page, ln in (("config", 0x83, 0xB6, 0), ("colours", 0x88, 0xB8, 0),
                                    ("perkey-BC", 0x89, 0xBC, 0x40), ("perkey-C0", 0x89, 0xC0, 0x40)):
            try:
                buf = kb.read_page(cmd, page, ln)
                print(f"{name}:")
                hexdump(buf)
            except OSError as e:
                print(f"{name}: {e}", file=sys.stderr)


if __name__ == "__main__":
    main()
