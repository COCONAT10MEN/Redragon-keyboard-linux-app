"""Minimal hidraw feature-report access with a strict command allow-list.

Report 5 on this keyboard is shared with the Sinowealth ISP bootloader
(0x75 jump-to-bootloader, 0x45 erase, ...), so nothing outside the
allow-lists below is ever sent.
"""
import fcntl
import glob
import os

VID, PID = 0x258A, 0x0049
CMD_LEN = 6        # report 5: 05 CMD PAGE 00 LEN 00
DATA_LEN = 1032    # report 6: 06 CMD PAGE 00 LEN 00 00 00 + 1024 data bytes

# (cmd, page) pairs. Reads have bit 7 set.
READ_REQUESTS = {
    (0x83, 0xB6),  # config page
    (0x88, 0xB8),  # colour table
    (0x89, 0xBC),  # per-key colours, page 1
    (0x89, 0xC0),  # per-key colours, page 2
}
WRITE_REQUESTS = {
    (0x03, 0xB6),  # config page (commit)
    (0x08, 0xB8),  # colour table
    (0x09, 0xBC),  # per-key colours, page 1
}


class DeviceError(Exception):
    pass


def _ioc(direction, nr, size):
    return (direction << 30) | (size << 16) | (ord("H") << 8) | nr


def _set_feature(n):
    return _ioc(3, 0x06, n)


def _get_feature(n):
    return _ioc(3, 0x07, n)


def find_device():
    """Return the /dev/hidrawN node of the keyboard's vendor interface (interface 1)."""
    want = f"HID_ID=0003:{VID:08X}:{PID:08X}"
    for path in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
        try:
            with open(os.path.join(path, "device/uevent")) as f:
                uevent = f.read()
        except OSError:
            continue
        if want in uevent and "/input1" in uevent:
            return "/dev/" + os.path.basename(path)
    raise DeviceError("Keyboard 258a:0049 not found (is it plugged in?)")


class Keyboard:
    def __init__(self, path=None):
        self.path = path or find_device()
        try:
            self.fd = os.open(self.path, os.O_RDWR)
        except PermissionError:
            raise DeviceError(
                f"No permission to open {self.path}. Install the udev rule: "
                "sudo ./install.sh --udev (then replug the keyboard)")

    def close(self):
        os.close(self.fd)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def read_page(self, cmd, page, length=0x00):
        """Request a page via report 5 and fetch it via report 6. Returns 1032 bytes."""
        if (cmd, page) not in READ_REQUESTS:
            raise DeviceError(f"read request {cmd:02x}/{page:02x} is not allow-listed")
        req = bytearray([0x05, cmd, page, 0x00, length, 0x00])
        fcntl.ioctl(self.fd, _set_feature(CMD_LEN), req)
        buf = bytearray(DATA_LEN)
        buf[0] = 0x06
        fcntl.ioctl(self.fd, _get_feature(DATA_LEN), buf)
        return bytes(buf)

    def write_page(self, cmd, page, length, data):
        """Write 1024 data bytes with header 06 CMD PAGE 00 LEN 00 00 00."""
        if (cmd, page) not in WRITE_REQUESTS:
            raise DeviceError(f"write request {cmd:02x}/{page:02x} is not allow-listed")
        if len(data) != DATA_LEN - 8:
            raise DeviceError("data must be exactly 1024 bytes")
        buf = bytearray([0x06, cmd, page, 0x00, length, 0x00, 0x00, 0x00]) + bytes(data)
        fcntl.ioctl(self.fd, _set_feature(DATA_LEN), buf)
