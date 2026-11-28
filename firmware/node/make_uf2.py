# After a build, also write fieldnode.uf2 next to firmware.hex. A UF2 file can be dragged onto
# the drive the board shows after a double press of its RST button, with no tools at all.
import os
import subprocess
import sys

Import("env")  # noqa: F821  (provided by PlatformIO)


def make_uf2(source, target, env):
    build_dir = env.subst("$BUILD_DIR")
    hex_file = os.path.join(build_dir, env.subst("${PROGNAME}.hex"))
    uf2_file = os.path.join(build_dir, "fieldnode.uf2")
    framework = env.PioPlatform().get_package_dir("framework-arduinoadafruitnrf52") or ""
    conv = os.path.join(framework, "tools", "uf2conv", "uf2conv.py")
    if not (os.path.isfile(conv) and os.path.isfile(hex_file)):
        print("make_uf2: skipped (converter or hex file not found)")
        return
    subprocess.check_call([sys.executable, conv, hex_file, "-c", "-f", "0xADA52840", "-o", uf2_file])


env.AddPostAction("$BUILD_DIR/${PROGNAME}.hex", make_uf2)  # noqa: F821
