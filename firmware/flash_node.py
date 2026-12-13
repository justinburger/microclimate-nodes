#!/usr/bin/env python3
"""Flash a field node (Heltec Mesh Node T114) from a Mac, starting from any firmware.

    cd firmware
    .venv/bin/python flash_node.py node_th      # or node, node_soil, node_wind

Plug the board in, start this, then press the board's RST button twice, quickly. If the Mac asks
"Allow accessory to connect?", click Allow. The rest runs by itself: the build, a check that the
board's loader matches the build, the flash, and one minute of the node's own report lines.

Why the button: a board asked over USB to enter its loader leaves it again after 3 seconds unless
the computer has connected to it by then, and a Mac will not connect to a USB device it has not
seen before until you click Allow. Entered with the button, the loader waits for as long as it takes.
"""
import glob
import os
import subprocess
import sys
import time

import serial

HERE = os.path.dirname(os.path.abspath(__file__))
NODE_DIR = os.path.join(HERE, "node")
PIO = os.path.join(HERE, ".venv", "bin", "pio")
NRFUTIL = os.path.expanduser("~/.platformio/packages/tool-adafruit-nrfutil/adafruit-nrfutil.py")
SOFTDEVICE = "6.1.1"  # the radio stack the build is linked for (see node/boards/*.json)
WAIT_LOADER_S = 40 * 60
LISTEN_S = 60

T0 = time.time()


def say(msg):
    print("[%5.0fs] %s" % (time.time() - T0, msg), flush=True)


def loader_drive():
    for vol in glob.glob("/Volumes/*"):
        if os.path.isfile(os.path.join(vol, "INFO_UF2.TXT")):
            return vol
    return None


def ports():
    return sorted(glob.glob("/dev/cu.usbmodem*"))


def build(env):
    say("building %s" % env)
    done = subprocess.run([PIO, "run", "-e", env], cwd=NODE_DIR, capture_output=True, text=True)
    if done.returncode != 0:
        print(done.stdout[-3000:], done.stderr[-3000:])
        sys.exit("the build failed")
    out = os.path.join(NODE_DIR, ".pio", "build", env)
    return os.path.join(out, "firmware.zip"), os.path.join(out, "fieldnode.uf2")


def wait_for_loader():
    say("waiting for the loader: press RST twice, and click Allow if the Mac asks")
    end = time.time() + WAIT_LOADER_S
    while time.time() < end:
        vol = loader_drive()
        if vol:
            return vol
        time.sleep(0.5)
    sys.exit("no loader drive appeared in %d minutes" % (WAIT_LOADER_S // 60))


def check_loader(vol):
    with open(os.path.join(vol, "INFO_UF2.TXT"), errors="replace") as f:
        info = f.read()
    print(info.strip(), flush=True)
    stack = [ln for ln in info.splitlines() if ln.lower().startswith("softdevice")]
    if not stack or SOFTDEVICE not in stack[0]:
        sys.exit("STOP: the build is linked for SoftDevice %s and this board reports: %s"
                 % (SOFTDEVICE, stack[0] if stack else "nothing"))


def flash_serial(package):
    """The loader's serial update: every block is acknowledged and the whole image is checked."""
    for _ in range(20):
        if ports():
            break
        time.sleep(0.25)
    if not ports():
        say("the loader has no serial port")
        return False
    port = ports()[0]
    say("flashing over %s" % port)
    done = subprocess.run([sys.executable, NRFUTIL, "dfu", "serial", "--package", package, "-p", port,
                           "-b", "115200", "--singlebank"], capture_output=True, text=True)
    tail = (done.stdout + done.stderr).strip().splitlines()[-4:]
    print("\n".join(tail), flush=True)
    return done.returncode == 0 and "Device programmed" in done.stdout


def flash_drive(vol, uf2):
    """The same as dragging the file onto the drive. The board restarts as the last block lands."""
    say("flashing by copying the file onto %s" % vol)
    try:
        with open(uf2, "rb") as src, open(os.path.join(vol, "fieldnode.uf2"), "wb") as dst:
            dst.write(src.read())
            dst.flush()
            os.fsync(dst.fileno())
    except OSError as err:  # the drive vanishing under the last write is the normal ending
        say("copy ended with: %s" % err)
    for _ in range(40):
        if not loader_drive():
            return True
        time.sleep(0.5)
    return False


def listen():
    """Open the node's USB serial port as soon as it shows, and print what it says."""
    say("waiting for the node to start")
    end = time.time() + 90
    port = None
    while time.time() < end and port is None:
        if not loader_drive() and ports():
            try:
                port = serial.Serial(ports()[0], 115200, timeout=0.2)
            except (OSError, serial.SerialException):
                time.sleep(0.05)
        else:
            time.sleep(0.05)
    if port is None:
        say("the node's serial port did not appear (it may still be running: check the server)")
        return 0
    say("listening on %s for %d seconds" % (port.port, LISTEN_S))
    lines, buf, end = 0, b"", time.time() + LISTEN_S
    while time.time() < end:
        try:
            buf += port.read(256)
        except (OSError, serial.SerialException):
            say("the port closed")
            break
        while b"\n" in buf:
            line, buf = buf.split(b"\n", 1)
            say("node: " + line.decode(errors="replace").strip())
            lines += 1
    return lines


def main():
    env = sys.argv[1] if len(sys.argv) > 1 else "node"
    package, uf2 = build(env)
    vol = loader_drive() or wait_for_loader()
    say("loader drive: %s" % vol)
    check_loader(vol)
    if not flash_serial(package):
        vol = loader_drive()
        if not vol or not flash_drive(vol, uf2):
            sys.exit("the flash did not go through")
    say("flashed")
    lines = listen()
    say("done, %d line(s) from the node" % lines)


if __name__ == "__main__":
    main()
