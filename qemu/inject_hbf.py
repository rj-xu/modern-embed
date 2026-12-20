#!/usr/bin/env python3
"""Inject the HBF device into a QEMU source tree.

Version-robust alternative to `git apply`: copies qemu/device/hbf.[ch] into
hw/misc/, registers the device in meson.build, and hooks it into mps2-an500.
Idempotent: safe to run multiple times.
"""
from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def fail(msg: str) -> "NoReturn":
    raise SystemExit(f"[inject] ERROR: {msg}")


def inject(qemu_src: Path) -> None:
    qemu_src = Path(qemu_src)
    hw_misc = qemu_src / "hw" / "misc"
    hw_arm = qemu_src / "hw" / "arm"
    if not (hw_misc / "meson.build").exists():
        fail(f"not a QEMU source tree: {qemu_src}")
    if not (hw_arm / "mps2.c").exists():
        fail(f"mps2.c not found: {hw_arm / 'mps2.c'}")

    # 1. Copy device sources
    for name in ("hbf.c", "hbf.h"):
        src = HERE / "device" / name
        dst = hw_misc / name
        shutil.copyfile(src, dst)
        print(f"[inject] copied {src.name} -> {dst}")

    # 2. meson.build registration
    meson = hw_misc / "meson.build"
    text = meson.read_text(encoding="utf-8")
    if "hbf.c" not in text:
        text = ("# modern-embed: HBF controller\n"
                "specific_ss.add(when: 'CONFIG_HBF', if_true: files('hbf.c'))\n"
                + text)
        meson.write_text(text, encoding="utf-8")
        print("[inject] registered hbf.c in hw/misc/meson.build")

    # 3. Kconfig: add CONFIG_HBF
    kconfig = hw_misc / "Kconfig"
    if kconfig.exists():
        kt = kconfig.read_text(encoding="utf-8")
        if "config HBF" not in kt:
            kt += "\nconfig HBF\n    bool\n    default y if MPS2\n"
            kconfig.write_text(kt, encoding="utf-8")
            print("[inject] added CONFIG_HBF to hw/misc/Kconfig")

    # 4. hook into mps2.c
    mps2 = hw_arm / "mps2.c"
    text = mps2.read_text(encoding="utf-8")
    if "hbf-ctrl" not in text:
        # Insert after the line that creates the nvic.
        m = re.search(r"(\s*DeviceState \*nvic\s*=.*?;\n)", text)
        if not m:
            fail("could not locate NVIC creation in mps2.c")
        insert = m.group(1) + (
            "\n    /* modern-embed: HBF controller at 0x40020000, IRQ -> NVIC[6] */\n"
            "    DeviceState *hbf = sysbus_create_varargs(\"hbf-ctrl\", 0x40020000,\n"
            "                          qdev_get_gpio_in(nvic, 6), NULL);\n"
            "    qdev_prop_set_string(hbf, \"backing-file\", \"hbf_image.bin\");\n"
        )
        text = text[:m.start()] + insert + text[m.end():]
        mps2.write_text(text, encoding="utf-8")
        print("[inject] hooked hbf-ctrl into mps2.c AN500")


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    inject(Path(sys.argv[1]))


if __name__ == "__main__":
    main()
