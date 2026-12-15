"""Opt-in local patch for the supplied CJS Player Module. No CJS files bundled."""
import argparse
import hashlib
from pathlib import Path
import tempfile

SOURCE = Path(__file__).resolve().parents[1] / "dcs/mfd"
SCRIPTS = "Cockpit/Scripts/"
DEVICES = SCRIPTS + "devices.lua"
INIT = SCRIPTS + "device_init.lua"
MENU = SCRIPTS + "Multipurpose_Display_Group/Common/indicator/Pages/MPD/Menu_TAC.lua"
DEVICE = SCRIPTS + "GrowlerMfdTest.lua"
HASHES = {
    DEVICES: "f55ec72f5e7e4ff9171b650cf838e54ee586ec7c7ee2b86ef10938984322701d",
    INIT: "a62b81f259137a4b2da0ebdf786632c583a3977459ed5f800f1e95ff29f6e483",
    MENU: "0c8e6b9f7979560710e1e33b5422cf5c87d396fb423490627840ec1139179fcc",
    "Input/EA-18G/joystick/default.lua": "aca8eb8637ed3181e7b82c2f42e6af36169be53bf6c7684aba795019880aa39e",
    "Input/EA-18G/keyboard/default.lua": "badcce215203c5f4197848ec3da74190e998175cc0ae88261af01c5a5027ec77",
}


def patched(original):
    out = original.copy()
    out[DEVICES] += b'\ndevices.GROWLER_MFD_TEST = counter()\n'
    out[INIT] += (b'\ncreators[devices.GROWLER_MFD_TEST] = {"avLuaDevice", '
                  b'LockOn_Options.script_path.."GrowlerMfdTest.lua"}\n')
    out[MENU] += b"\ndo\n" + (SOURCE / "page.lua").read_bytes() + b"\nend\n"
    out[DEVICE] = (SOURCE / "device.lua").read_bytes()
    for path in original:
        if path.startswith("Input/"):
            head, marker, tail = original[path].rpartition(b"return res")
            if not marker or tail.strip():
                raise ValueError(f"Unexpected input profile {path}")
            out[path] = head + (
                b'res.keyCommands[#res.keyCommands+1] = {name="Growler HSD Test Toggle", '
                b'category="Growler", cockpit_device_id=devices.GROWLER_MFD_TEST, '
                b'down=3001, up=3001, value_down=1, value_up=0}\n'
            ) + marker + tail
    return out


def replace(path, data):
    if data is None:
        path.unlink()
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        staged = Path(tmp.name)
        tmp.write(data)
    try:
        staged.replace(path)
    finally:
        staged.unlink(missing_ok=True)


def apply(root, mode):
    root = root.resolve(strict=True)
    backup = root / ".growler-mfd-test-backup"
    paths = [*HASHES, DEVICE]
    for name in paths + [backup.name]:
        if (root / name).resolve() != root / name:
            raise ValueError(f"Unexpected link at {name}")
    saved = {name: backup / (name.replace("/", "_") + ".bak") for name in HASHES}
    restoring = mode == "remove"
    installed = backup.is_dir() and (root / DEVICE).is_file()
    original = {}
    for name, digest in HASHES.items():
        path = saved[name] if restoring or installed else root / name
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"Unsupported version or modified file: {path}")
        original[name] = data
    changes = patched(original)
    if restoring or installed:
        for name, data in changes.items():
            if (root / name).read_bytes() != data:
                raise ValueError(f"Changed since install, refusing to overwrite {name}")
        if not restoring:
            print("Already installed and verified.")
            return
    else:
        if backup.exists() or (root / DEVICE).exists():
            raise ValueError("Existing backup or test device. Check installation first.")
        if mode == "check":
            return
        backup.mkdir()
        for name, path in saved.items():
            path.write_bytes(original[name])
    original[DEVICE] = None
    before, after = (changes, original) if restoring else (original, changes)
    done = []
    try:
        for name in paths:
            replace(root / name, after[name])
            done.append(name)
    except OSError:
        for name in reversed(done):
            replace(root / name, before[name])
        raise
    if restoring:
        for path in saved.values():
            path.unlink()
        backup.rmdir()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["check", "install", "remove"])
    parser.add_argument("player", type=Path)
    args = parser.parse_args()
    try:
        apply(args.player, args.mode)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"MFD test stopped: {exc}\n")
    print(f"MFD test {args.mode} OK: {args.player.resolve()}")
