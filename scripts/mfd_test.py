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
# Allow safe removal of the pre-diagnostics probe after updating this checkout.
PREVIOUS = {
    MENU: "29ad49612e97a4d16e98fce9936bbd9fcb607cba232e21175faa24d5a8ef3b4c",
    DEVICE: "c3aef6f68a98b6983d2faf4694bca968da1254b98a1b26f56103859a09bf5dca",
}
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


def apply(root, mode, report=lambda message: None):
    root = root.resolve(strict=True)
    backup = root / ".growler-mfd-test-backup"
    paths = [*HASHES, DEVICE]
    for name in paths + [backup.name]:
        if (root / name).resolve() != root / name:
            raise ValueError(f"Unexpected link at {name}")
    saved = {name: backup / (name.replace("/", "_") + ".bak") for name in HASHES}
    restoring = mode == "remove"
    installed = backup.is_dir() and (root / DEVICE).is_file()
    report(f"apply mode={mode} installed={installed} backup={backup}")
    original = {}
    for name, digest in HASHES.items():
        path = saved[name] if restoring or installed else root / name
        data = path.read_bytes()
        actual = hashlib.sha256(data).hexdigest()
        report(f"verify {name} sha256={actual}")
        if actual != digest:
            raise ValueError(f"Unsupported version or modified file: {path}")
        original[name] = data
    changes = patched(original)
    if restoring or installed:
        current = {name: (root / name).read_bytes() for name in paths}
        legacy = all(hashlib.sha256(current[n]).hexdigest() == h for n,h in PREVIOUS.items())
        for name, data in changes.items():
            if current[name] != data and not (legacy and name in PREVIOUS):
                raise ValueError(f"Changed since install, refusing to overwrite {name}")
            report(f"verify installed {name} OK")
        if legacy:
            if not restoring:
                raise ValueError("Older probe detected. Run uninstall-mfd.bat then autoinstall-mfd.bat.")
            changes = current
        if not restoring:
            report("Already installed and verified.")
            return
    else:
        if backup.exists() or (root / DEVICE).exists():
            raise ValueError("Existing backup or test device. Check installation first.")
        if mode == "check":
            return
        backup.mkdir()
        try:
            for name, path in saved.items():
                path.write_bytes(original[name])
                report(f"backup {name}")
        except OSError:
            for path in saved.values():
                path.unlink(missing_ok=True)
            backup.rmdir()
            raise
    original[DEVICE] = None
    before, after = (changes, original) if restoring else (original, changes)
    done = []
    try:
        for name in paths:
            replace(root / name, after[name])
            done.append(name)
            if after[name] is None:
                if (root / name).exists():
                    raise OSError(f"Removal failed: {name}")
            elif (root / name).read_bytes() != after[name]:
                raise OSError(f"Write verification failed: {name}")
            report(f"{mode} verified {name}")
    except OSError:
        report(f"rollback {len(done)} file(s)")
        for name in reversed(done):
            replace(root / name, before[name])
            report(f"rollback restored {name}")
        if not restoring:
            for path in saved.values():
                path.unlink()
            backup.rmdir()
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
        apply(args.player, args.mode, print)
    except (OSError, ValueError) as exc:
        print(f"MFD test stopped: {exc}")
        parser.exit(1)
    print(f"MFD test {args.mode} OK: {args.player.resolve()}")
