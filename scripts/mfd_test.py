"""Opt-in local patch for the supplied CJS Player Module. No CJS files bundled."""
import argparse
import hashlib
import json
import re
from pathlib import Path
import uuid
import secrets

SOURCE = Path(__file__).resolve().parents[1] / "dcs/mfd"
SCRIPTS = "Cockpit/Scripts/"
DEVICES = SCRIPTS + "devices.lua"
INIT = SCRIPTS + "device_init.lua"
MENU = SCRIPTS + "Multipurpose_Display_Group/Common/indicator/Pages/MPD/Menu_TAC.lua"
SA = SCRIPTS + "Multipurpose_Display_Group/Common/indicator/Pages/MPD/SA/SA.lua"
DYNAMIC = SA.replace("/SA.lua", "/SA_Dynamic_Symbols.lua")
RDR = SA.rsplit("SA/", 1)[0] + "RDR/"
HSI = SA.rsplit("SA/", 1)[0] + "HSI/HSI_MAIN.lua"
HSI_COMMON = HSI.replace("HSI_MAIN.lua", "HSI_BACKUP_COMMON.lua")
HSI_FILES = {
    HSI: "2a9c54606797518c36f421804fdef3b2298e54f349a3adcfabdb9e3f7e7a14da",
    HSI_COMMON: "f97d9a76213c6affbe8dad12bcf426b212d1d6aa3fbf139be42ae958027727df",
}
RADAR = {
    RDR + "RDR_AA_AG_BASE.lua": "5a238bfc070c6042de3c37135dcec3212149c3e725df1126aa751b1b93c14260",
    RDR + "RDR_AA_AG.lua": "ddfccc0ed26a88c17cc1beb4cb9fc525723dbf8aaa10965f94c3275d031ecd40",
    RDR + "RDR_AA_BASE.lua": "6b93d11279fab5241cccf2d65436d0fbc85eea2f7bfb6cc6aa75a4dc44d6173e",
    RDR + "RDR_AA_MAIN_PBs.lua": "a4fc04e9eb108a32b4661a9ba3af1067ad7de7bba05ede43d07c53ff592d07aa",
    RDR + "RDR_AA_SPECIAL.lua": "764b6ab3f55c95f97f9714a97e47d40787c21d30067655236dd4c60bd2f815b7",
    RDR + "RDR_AA.lua": "a9d6ab58fb1db4d8b7fbaf7f47abd81ceed51c302b4d99d125f8b491ab6e1d5e",
    RDR + "RDR_AG_BASE.lua": "af24e0a5e5f946b1486b2873a59d5c5af3090a5acfe6166a1325383b029b25a1",
    RDR + "RDR_AG_MAIN_PBs.lua": "f9a3f6ad50f5bf4f21bb369ff958910f040c5eb65c0f2a0282aa43c0a7808785",
    RDR + "RDR_AG.lua": "9ba40f5a1381e004550e66387930e7637212d45bdaab26b0eddfcf7ea50cd2a2",
}
R23_HSI = "d8b394dcff89e5b97cfab386b0625f22694a3a4e5e7f3839bd1da7cae3e6e400"
R23_DEVICE = "ba0e37d4a94db01ec0501c0f2c449890e76383219d057b26fbaabbc64add8965"
R22_ADAPTER = "ad169428c0187c08f3d5c59d705b6b8885bd4f994ce1d049b52116bc1e8b0fd4"
OLD_RADAR = {
    RDR + "RDR_AA_MAIN_PBs.lua": "f62aaaf74f60891664034f86dc4c74731db89cdbbe601248adcdb5e838f37aaa",
    RDR + "RDR_AG_MAIN_PBs.lua": "d3142b8d160e8b2358d9545844545606625c6d1275044275f9d754d489d70107",
}
R22_HSI = "523d7794cc4ceecfc2a5870206df7c185761ef1333fefe83b9e90252d8d54b2e"
R22_DEVICE = "d1b1d2ad753f780588ac7fb6bb73d1de13b72b2619c0af75edee4a26482149d9"
R21_SA = "6d58d07eb7f78da36ecc82fa49249bebff9cab1a7cd464d9269f8911da0a2f1d"
R21_DEVICE = "6a41f9e4e70c7814ba3fa609a5610c722f86be4a846454632b092aad6594e4c0"
R21_ADAPTER = "3440ee64abdeb8c1780b5a4180d4da545fc79f49f8b47c81829ff910c69b1ff2"
R20_SA = "d2290e2debca5aa0086c0769942efb55a2bbaf0379806062e986616f80c4c351"
R20_DEVICE = "2c7acee604c93f6f4796a2f7222a5b318b17035f2b9ed1c338e205d578591504"
R20_ADAPTER = "dd8c9b465f4f0e67cfa39b423b5c220c1a8a159ccd278b46b12885dfb272fcdc"
R19_SA = "0c0247916438365b6d0e9a90a24129e8d9e6050be9f6feeefc60d92542f7ad6a"
R19_DEVICE = "fe07e382664ef84108d2c7831d5ae21a35d1455d6ccb87ac3496645fdb8c5724"
R19_ADAPTER = "6c07d29cf4f5da0a072fff853b111512a0e887ec0583b14fad431032678c5224"
R18_SA = "38ff5a9338cca118b9b8ae5fd082f7e2649be4973333af2d140a644924994d9c"
R18_DEVICE = "55619e05fd8ff04f605f3ecc41336989a427a177df2a7000500b7777d022c1aa"
R16_ADAPTER = "f7fc698b17af784445c73d378874ec73f307074886a6494ece818c5c1763dfa7"
R17_SA = "822ad6e6e978151adc0528ec92f36d9bda39eab2815ef0aa3d19e13c489d9686"
R17_DEVICE = "d101d1ad665e1c98fdc598740db8e16e0e2f57360a2ee849f2fe8c2d4571d5a9"
R12_CLICK = "75ef65093169e79a093bcd7741c4d8cbdc980b0e973ba49c2108eb850b7b533b"
R12_DYNAMIC = "99fde4134eafad593abeade7dc06994ad0d0cbb42c83d3e1c72be20c36531890"
R12_HELPER = "16590c8e1837f11fa9e0c0d59361bd2ddf58a9f2213395f8d6b99ae065b739a3"
DYNAMIC_HASH = "1aed81d3671b2cdbd7f134009beb84512eeb22b95c1e541d6d9efa8746a2d57c"
CLICK = SCRIPTS + "clickabledata.lua"
R11_DEVICE = "c306d6a3d89218058a623ad19c4fbb0327e4bf6e235d8d1a80ce06f4d22b2831"
R11_SA = "c636b0683d52af675a9c8f7e4916b6603650be92d8c8dd6a6fbaf863e9b73c9b"
R16_SA = "755daaf0621c7188ef594122505d43a515154026d632b5e4df2666f916ef76e5"
R16_DEVICE = "40da364bd76a3b5dba03d5184afcb6307788dc223e9bc0b97aae138e63966543"
R15_SA = "1f8fa9561ecc0b0934055db1b7b585004061ae7b2eec9d0b9e9b706fd7f23655"
R15_DEVICE = "46513ab512ff7f1e8374429b309e2a979fbde0533be6d3ebdda82205e41b899e"
R15_ADAPTER = "6d0e8c44952c6918ddc8f6f5951655947778f6aed904aab13c5392fdb7dc6453"
R14_SA = "36e839697cbc32d50ac007e52fcdc7e03589954f705df8304517c6943874fadf"
R14_DEVICE = "d247fba273ca5598e642636f00ef8d105a930403b051f686fac223b45f882733"
R14_ADAPTER = "77be41cf800c8aa58fdcc1bb008637311b5bb4fab74a1361fe500b30d6feda7a"
R13_SA = "a5c6edc5a8c3c1896955e86618ee98e010c20473125f3818dc2a7cbd407bc324"
R13_DEVICE = "72b0a0300961508a5bcddd2a82d2dca0549852ca6eeee1ff674f811e981c2a49"
R13_ADAPTER = "e4da7fcf3f6c6bd6b9adf68b7a88bcf7b7fb9d5960ae08a9770bcacfa687fb9d"
R12_SA = "30aeee2a24892f6aa83961dc525845e235a341fc437182814be392a567585872"
R12_DEVICE = "14c6d5fc5b40354baa7ea84c5728d779617e9a9a56a30973b2ba560188dc8720"
R11_ADAPTER = "56db65603e4087a96e64e0261ff721a3ae0c642fb87225e2770b50a4afc00007"
R10_SA = "5ff7754648b1ba5d19dd36094912e79094cdde8b86491477ed4d4f0469bf949f"
R8_HELPER = "0f888b5ce96cd38b54784c6fb8d1685b1b5baea30e56896ffa0884bd76be01cf"
CHECK = SCRIPTS + "Multipurpose_Display_Group/Common/indicator/Pages/MPD/Checklists.lua"
CHECK_HASH = "fb948097fc32c2a73ee7d1e0ea029caddec38e703f20cc78e0e819fe326bde29"
SA_HASH = "af15d3d4eb581040cbacce018137eab2d805825bcfc0c0f2b081963624aba3f9"
DEVICE = SCRIPTS + "GrowlerMfdTest.lua"
# Allow safe removal of the pre-diagnostics probe after updating this checkout.
PREVIOUS = {
    MENU: "29ad49612e97a4d16e98fce9936bbd9fcb607cba232e21175faa24d5a8ef3b4c",
    DEVICE: "c3aef6f68a98b6983d2faf4694bca968da1254b98a1b26f56103859a09bf5dca",
}
REVISION_2 = {
    MENU: "aaa3d666610354f5ce253260036c5b1d84d3f29c6e10a27df871e970008f1242",
    DEVICE: "cdde30647822069f907c18f726c922b0f8124cd18151258ee5713e2125120e01",
}
REVISION_3 = {
    MENU: "b24660946a9a5579aa430168dde90f46936327f3a883e0266c5869c59b5e2749",
    DEVICE: "c20ed6b035a43ff36a854d17c85fcf6cbd03190653c6a4f7bcf02076b0311651",
}
REVISION_4 = {
    MENU: "5c8835516d1ef003127dc50a67e7a0d63e4fafcbcea162e99b3199511ef02248",
    DEVICE: "e7039fbc93c8978880b5709c87b0d02782ed274b84c8a920d9c9e0a5559c1c1a",
    "Input/EA-18G/joystick/default.lua": "3a9ee4d4235441957797a5557fa078e44e890f8e7ac7b8db03aa9014b2e2ad12",
    "Input/EA-18G/keyboard/default.lua": "8798a04d12fd5c66b4355c57121089c6d2b47a19a2e7a50dc7ffc64283268c3b",
}
REVISION_5 = {
    MENU: "2533054bd42c4a32d3cff76697cf60692c458fcb425d511cc5c67eb0ea3037df",
    DEVICE: "18467e0d524f96a2e62d45229c81d865ad716c3f07507449aa4991049654650f",
}
PANEL = "Scripts/Hooks/Growler_NativePanel.lua"
LINK = "Scripts/GrowlerNativePanel/mfd10.link"  # r10 removal only
R10_DEVICE = "cc19e5d10639a3613e2c7e43d028acbf77fc6f3c4d0dbd7372d9f28cb31a9f53"
R10_ADAPTER = "a8286a1701b6658881c523046a5001042b862d939f75e676480b92d0606b10b6"
CONFIG = b'0, "GRW_EW_CONFIG"'

REVISION_9 = {
    CHECK: "88d1c84ad65c35835d8ef864cd959fd2e947276d80e0fbb336368139d3f7ac9a",
    DEVICE: "82f38904752afa1b638188218dc53463d5cbbb0d6a91752e5d9b27c3bf3d45a9",
}
REVISION_8 = {
    MENU: "f855504204a140a0297adc4de09ddc2974317ebb4aa36467b1bfb6ef92758ba1",
    SA: "ec3c43c2a1d7a511a6abd3461bc42c7e17afba00abb905ff2741fbe7b1814f27",
    DEVICE: "3ee789de80ca814285fb2ce1bba630a39a7996fbec4f1a3fe5950bec6fb26d13",
}
REVISION_6 = {
    MENU: "78ebb7c88e5fcee744c7d18326461d804460a39ce457fa564352e85dd71598a3",
    DEVICE: "02307e9d6cc69b831c46a5e1453a0b40b51c5031bed19900ad96bd86c935031c",
}
R6_HELPER = "6ee77a0929de70b00407ee35bf1b27b1f6f1de742f89da6e15b8755ec7920202"
R5_HELPER = "8da69c6b14d56311b50bc957391013485c5a9851d6d4cda4342c0361d073d120"
ROUTE_DEFS = {
    SCRIPTS + "command_defs.lua": "9d6b1dd53224e64dc4f6ec1da726687bae5e755b7497a21ef3209dee5b1be0c5",
    SCRIPTS + "clickabledata.lua": "1233c73254b60151bef87f9074906b231944cb83e656b1fdad4c9fe1367203e7",
}
LOADER = "Scripts/Input/Loader.lua"
KEYS = ("Test Toggle", "Focus", "Step", "Select", "Back", "Left", "Right", "Up", "Down")
HASHES = {
    DEVICES: "f55ec72f5e7e4ff9171b650cf838e54ee586ec7c7ee2b86ef10938984322701d",
    INIT: "a62b81f259137a4b2da0ebdf786632c583a3977459ed5f800f1e95ff29f6e483",
    MENU: "0c8e6b9f7979560710e1e33b5422cf5c87d396fb423490627840ec1139179fcc",
    "Input/EA-18G/joystick/default.lua": "aca8eb8637ed3181e7b82c2f42e6af36169be53bf6c7684aba795019880aa39e",
    "Input/EA-18G/keyboard/default.lua": "badcce215203c5f4197848ec3da74190e998175cc0ae88261af01c5a5027ec77",
}


def stock_subset(data, name):
    """Keep the original definitions outside the temporary element parent."""
    header = re.match(rb"(?:dofile\([^\r\n]+\)\r?\n)+", data)
    if not header:
        raise ValueError(f"Missing indicator definitions in {name}")
    return (header[0] + (SOURCE / "stock.lua").read_bytes() +
            b"\ngrowlerStock(function()\n" + data[header.end():] +
            b'\nend, "GRW_STOCK_' + name.encode() + b'")\n')


def patched(original, *, revision=12):
    out = original.copy()
    out[DEVICES] += b'\ndevices.GROWLER_MFD_TEST = counter()\n'
    out[INIT] += (b'\ncreators[devices.GROWLER_MFD_TEST] = {"avLuaDevice", '
                  b'LockOn_Options.script_path.."GrowlerMfdTest.lua"}\n')
    if revision == 12:
        out[CLICK] += b"\ndo\n" + (SOURCE / "clickable.lua").read_bytes() + b"\nend\n"
        for name in RADAR:
            if name in original:
                out[name] = stock_subset(original[name], Path(name).stem)
                if name.endswith("_MAIN_PBs.lua"):
                    out[name] += b"\ndo\n" + (SOURCE / "radar.lua").read_bytes() + b"\nend\n"
        if HSI in original:
            for name in HSI_FILES:
                out[name] = stock_subset(original[name], Path(name).stem)
            out[HSI] += b"\ndo\n" + (SOURCE / "page.lua").read_bytes() + b"\nend\n"
        else:
            # Legacy fullscreen SA builds are removal-only. Verify their
            # installed SA and device against the pinned revisions below.
            out[DYNAMIC] = stock_subset(original[DYNAMIC], "DYNAMIC")
    out[DEVICE] = (SOURCE / "device.lua").read_bytes()
    for path in original:
        if path.startswith("Input/"):
            head, marker, tail = original[path].rpartition(b"return res")
            if not marker or tail.strip():
                raise ValueError(f"Unexpected input profile {path}")
            if revision >= 8:
                # Mark existing commands only. Do not change their DCS hashes or bindings.
                tag = b"""
for _, c in ipairs(res.keyCommands or {}) do
    if c.cockpit_device_id == devices.HOTAS and c.down == hotas_commands.STICK_SENSOR_CONTROL_LEFT then
        c.growler_hsd_rev = 8
    end
end
for _, c in ipairs(res.axisCommands or {}) do
    if c.cockpit_device_id == devices.HOTAS and c.action == hotas_commands.THROTTLE_DESIGNATOR_CONTROLLER_HOR_AXIS then
        c.growler_hsd_rev = 8
    end
end
"""
                if revision == 12:
                    tag = tag.replace(b"growler_hsd_rev = 8", b"growler_hsd_rev = 12")
                out[path] = head + tag + marker + tail
                continue
            # Reconstruct legacy profiles for byte-for-byte uninstall checks.
            commands = []
            flag = f"growler_hsd_rev={revision}, " if revision >= 5 else ""
            labels = KEYS if revision >= 3 else KEYS[:1]
            for code, label in enumerate(labels, 3001):
                commands.append(
                    f'res.keyCommands[#res.keyCommands+1] = {{name="Growler HSD {label}", '
                    f'{flag}category="Growler", cockpit_device_id=devices.GROWLER_MFD_TEST, '
                    f'down={code}, up={code}, value_down=1, value_up=0}}\n')
            if revision >= 3 and "/joystick/" in path:
                for code, axis in enumerate(("X", "Y"), 3010):
                    commands.append(
                        f'res.axisCommands[#res.axisCommands+1] = {{name="Growler HSD Slew {axis}", '
                        f'{flag}category="Growler", cockpit_device_id=devices.GROWLER_MFD_TEST, action={code}}}\n')
            out[path] = head + "".join(commands).encode() + marker + tail
    return out


def configured(data, config):
    # Only substitute the fixed template, never evaluate backup text as Lua.
    if (not isinstance(config, str) or not re.fullmatch(r"[0-9]{5} [a-f0-9]{64}", config)
            or not 49152 <= int(config[:5]) <= 65535 or data.count(CONFIG) != 1):
        raise ValueError("Invalid EW configuration or template. Preserve the backup.")
    return data.replace(CONFIG, f'{config[:5]}, "{config[6:]}"'.encode())


def patch_panel(data, previous=None, old_config=None, adapter_hash=R11_ADAPTER):
    anchor = b"  DCS.setUserCallbacks(hook)"
    required = (b"function hook.onSimulationFrame()", b"function hook.onSimulationStop()",
                b"local state", b"lastReply", b"state.esm", b"state.xmit", b"GrowlerNativePanel")
    if previous is None:
        required += (b"local function command(action, value)", b"state.commandContext", b"uiReady", b"lastAccepted")
    if b"mfd10.link" in data or b"EW panel r" in data or data.count(anchor) != 1 or not all(item in data for item in required):
        raise ValueError("Incompatible Growler panel. Preserve the existing hook.")
    nl = b"\r\n" if b"\r\n" in data else b"\n"
    adapter = (SOURCE / "ew_panel.lua").read_bytes().replace(b"\r\n", b"\n")
    if previous is None or adapter_hash in (R16_ADAPTER, R19_ADAPTER, R20_ADAPTER, R21_ADAPTER, R22_ADAPTER):
        # A short cockpit lease requests the existing map feed without opening the GUI.
        feed = b"map_visible=shown,dlink_scope=shown and page=='MAP' and not hsd.jetBusy"
        if data.count(feed) != 1 or b"tactical.scene(" not in data:
            raise ValueError("Unsupported native HSD hook. Preserve the existing hook.")
        active = b"(hsd.mfdUntil and socket.gettime()<hsd.mfdUntil)"
        data = data.replace(feed, b"map_visible=shown or " + active +
                            b" or false,dlink_scope=((shown and page=='MAP') or " + active + b") and not hsd.jetBusy")
    if previous is not None:
        before, after = data.split(anchor)
        end = len(previous) - len(anchor + after + nl)
        adapter = previous[len(before):end].replace(b"\r\n", b"\n")
        if old_config is not None:
            clean = adapter.replace(configured(CONFIG, old_config), CONFIG, 1)
            if hashlib.sha256(clean).hexdigest() != adapter_hash:
                raise ValueError("Modified previous EW panel. Preserve the backup.")
        elif hashlib.sha256(adapter).hexdigest() != R10_ADAPTER:
            raise ValueError("Modified revision 10 panel. Preserve the backup.")
    return data.replace(anchor, adapter.replace(b"\n", nl) + nl + anchor)


def patch_loader(data, *, old_loader=None, legacy=None):
    """Add local Lua only at the two resolved-profile boundaries. Preserve other mods."""
    if b"growlerResolvedInput" in data or b"\0" in data:
        raise ValueError("Existing HSD hook or unsupported DCS input loader")
    if old_loader is None:
        helper = (SOURCE / "resolved_input.lua").read_bytes().replace(b"\r\n", b"\n")
        args = b", profileName, modifiers"
    else:
        # Check the embedded helper and reconstruct the entire patch against
        # the saved loader so edits outside our hook are also detected.
        digest = {5: R5_HELPER, 6: R6_HELPER, 8: R8_HELPER, 12: R12_HELPER}[legacy]
        start = old_loader.find(f"-- GrowlerMFD resolved input r{legacy}.".encode())
        end = old_loader.find(b"local function addKeyCommands(", start)
        helper = old_loader[start:end].replace(b"\r\n", b"\n").strip()
        if start < 0 or end < 0 or hashlib.sha256(helper).hexdigest() != digest:
            raise ValueError(f"Unrecognized revision {legacy} loader. Preserve the backup.")
        args = b"" if legacy == 5 else b", profileName, modifiers"
    for kind, var, title in ((b"keys", b"keyCommands", b"Key"), (b"axes", b"axisCommands", b"Axis")):
        signature = rb"(?m)^local function add" + title + rb"Commands\(profileName, layerName, modifiers\)[ \t]*\r?\n"
        getter = rb"[ \t]+local " + var + rb"[ \t]*=[ \t]*InputData\.getProfile" + title + rb"Commands\(profileName\)[ \t]*\r?\n"
        matches = list(re.finditer(signature + getter, data))
        loop = re.findall(rb"(?m)^[ \t]*for i, command in ipairs\(" + var + rb"\) do", data)
        if len(matches) != 1 or len(loop) != 1 or b"Input.add" + title + b"Combo(" not in data:
            raise ValueError(f"Unknown DCS {kind.decode()} loader layout. No patch applied.")
        match = matches[0]
        nl = b"\r\n" if match[0].endswith(b"\r\n") else b"\n"
        prefix = helper.rstrip().replace(b"\n", nl) + nl + nl if kind == b"keys" else b""
        call = b'    ' + var + b' = growlerResolvedInput(layerName, "' + kind + b'", ' + var + args + b')' + nl
        data = data[:match.start()] + prefix + match[0] + call + data[match.end():]
    if data.find(b"local function growlerResolvedInput") > data.find(b"axisCommands = growlerResolvedInput"):
        raise ValueError("Unexpected DCS loader function order")
    return data


def client_loader(dcs):
    if not dcs:
        raise ValueError("Specify the DCS client installation folder with --dcs-root.")
    dcs = Path(dcs).resolve(strict=True)
    if (not any((dcs / folder / "DCS.exe").is_file() for folder in ("bin", "bin-mt"))
            or any((dcs / folder / "DCS_server.exe").is_file() for folder in ("bin", "bin-mt"))):
        raise ValueError("Expected a DCS client installation, never a dedicated server.")
    loader = dcs / LOADER
    if not loader.is_file() or loader.resolve() != loader:
        raise ValueError(f"Missing or linked loader: {loader}")
    return loader


def replace(path, data):
    if data is None:
        path.unlink()
        return
    # Windows tempfile can retry an access denial as a filename collision.
    staged = path.with_name(f".growler-{uuid.uuid4().hex}.tmp")
    tmp = staged.open("xb")
    try:
        with tmp:
            tmp.write(data)
        staged.replace(path)
    finally:
        staged.unlink(missing_ok=True)


def apply(root, mode, report=lambda message: None, dcs_root=None):
    root = root.resolve(strict=True)
    backup = root / ".growler-mfd-test-backup"
    restoring = mode == "remove"
    # Only open and restore the page files owned by the installed version.
    hashes = HASHES.copy()
    if not backup.is_dir() or (backup / (HSI.replace("/", "_") + ".bak")).is_file():
        del hashes[MENU]
        hashes.update(HSI_FILES)
        hashes[CLICK] = ROUTE_DEFS[CLICK]
        hashes.update(RADAR)
    elif (backup / (SA.replace("/", "_") + ".bak")).is_file():
        hashes[SA] = SA_HASH
        if not (backup / (MENU.replace("/", "_") + ".bak")).is_file():
            del hashes[MENU]
            if (backup / (DYNAMIC.replace("/", "_") + ".bak")).is_file():
                hashes[DYNAMIC] = DYNAMIC_HASH
                hashes[CLICK] = ROUTE_DEFS[CLICK]
                if any((backup / (n.replace("/", "_") + ".bak")).exists() for n in RADAR):
                    hashes.update(RADAR)
    elif (backup / (CHECK.replace("/", "_") + ".bak")).is_file():
        del hashes[MENU]
        hashes[CHECK] = CHECK_HASH
    files = {name: root / name for name in (*hashes, DEVICE)}
    for path in [*files.values(), backup]:
        if path.resolve() != path:
            raise ValueError(f"Unexpected link at {path}")
    installed = backup.is_dir() and files[DEVICE].is_file()
    if not installed and (restoring or backup.exists() or files[DEVICE].exists()):
        raise ValueError("Missing or incomplete installation. Check the device and backup before proceeding.")
    report(f"apply mode={mode} installed={installed} backup={backup}")
    saved = {n: backup / (n.replace("/", "_") + ".bak") for n in hashes}
    original = {}
    for name, digest in hashes.items():
        data = (saved[name] if installed else files[name]).read_bytes()
        actual = hashlib.sha256(data).hexdigest()
        report(f"verify {name} sha256={actual}")
        if actual != digest:
            raise ValueError(f"Unsupported version or modified file: {name}")
        original[name] = data
    revisions = (PREVIOUS, REVISION_2, REVISION_3, REVISION_4, REVISION_5, REVISION_6)
    legacy = None
    if installed:
        current = {name: path.read_bytes() for name, path in files.items()}
        if MENU in original or CHECK in original:
            candidates = [(8, REVISION_8)] if SA in original else enumerate(revisions, 1)
            if CHECK in original:
                candidates = [(9, REVISION_9)]
            for number, version in candidates:
                if all(hashlib.sha256(current[n]).hexdigest() == h for n, h in version.items()):
                    legacy = number
                    break
            if not legacy:
                raise ValueError("Unknown previous installation or missing checklist backup. Preserve the backup.")
    # r10/r11 patched only static SA. Verify pinned script bytes, including
    # r11's per-install configuration, before allowing a legacy removal.
    prior_sa = installed and not legacy and SA in original and DYNAMIC not in original
    changes = patched(original, revision=legacy or (11 if prior_sa else 12))
    record = backup / "dcs-loader.json"
    if legacy:
        if not restoring:
            raise ValueError(f"Revision {legacy} detected. Run uninstall-mfd.bat then autoinstall-mfd.bat.")
        # Pinned hashes above cover the legacy menu, device and r4 input profiles.
        for name in version:
            changes[name] = current[name]
        report(f"Removing verified revision {legacy}.")
    if legacy and legacy < 5:
        if record.exists():
            raise ValueError("Unexpected loader backup for older revision")
    else:
        if not restoring:
            for name, expected in ROUTE_DEFS.items():
                if name not in original and hashlib.sha256((root / name).read_bytes()).hexdigest() != expected:
                    raise ValueError(f"Unsupported CJS input definitions: {name}")
        saved[LOADER] = backup / "Loader.lua.bak"
        if installed:
            info = json.loads(record.read_text(encoding="utf-8"))
            if not isinstance(info, dict) or not isinstance(info.get("dcs"), str):
                raise ValueError("Invalid loader backup metadata")
            if dcs_root and Path(dcs_root).resolve() != Path(info["dcs"]):
                raise ValueError("The installed DCS root differs from the selected root.")
            dcs_root = info["dcs"]
        loader = client_loader(dcs_root)
        report(f"Client input loader: {loader}")
        data = (saved[LOADER] if installed else loader).read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        report(f"verify {LOADER} sha256={digest}")
        if installed and digest != info.get("sha256"):
            raise ValueError("DCS loader backup hash mismatch")
        if installed:
            current[LOADER] = loader.read_bytes()
        dual = any(name in original for name in RADAR)
        hook_rev = legacy if legacy in (5, 6) else (8 if legacy or prior_sa else 18 if dual else 12)
        prior = current[LOADER] if installed and hook_rev != 18 and b"growlerResolvedInput" in current[LOADER] else None
        updated = patch_loader(data, old_loader=prior, legacy=hook_rev)
        report(f"resolved input hook r{hook_rev} sha256={hashlib.sha256(updated).hexdigest()}")
        if not installed:
            info = {"dcs": str(loader.parents[2]), "sha256": digest}

        r10 = prior_sa and hashlib.sha256(current[DEVICE]).hexdigest() == R10_DEVICE
        # Older fullscreen builds used only left DDI input and stock gates.
        installed_sa = hashlib.sha256(current[SA]).hexdigest() if installed and not legacy and SA in original else None
        previous = {R12_SA: 12, R13_SA: 13, R14_SA: 14, R15_SA: 15, R16_SA: 16, R17_SA: 17, R18_SA: 18, R19_SA: 19, R20_SA: 20, R21_SA: 21}.get(installed_sa)
        old_hsi = installed and HSI in original and {
            R22_HSI: R22_DEVICE, R23_HSI: R23_DEVICE,
        }.get(hashlib.sha256(current[HSI]).hexdigest())
        if dual and (old_hsi or previous):
            for name, digest in OLD_RADAR.items():
                if hashlib.sha256(current[name]).hexdigest() != digest:
                    raise ValueError("Modified legacy radar page. Preserve the backup.")
                changes[name] = current[name]
        if old_hsi:
            device = current[DEVICE]
            if "panel_sha256" in info:
                device = device.replace(configured(CONFIG, info.get("ew_config")), CONFIG, 1)
            if hashlib.sha256(device).hexdigest() != old_hsi:
                raise ValueError("Modified legacy HSI device. Preserve the backup.")
            if not restoring:
                raise ValueError("Older HSI revision detected. Run uninstall-mfd.bat then autoinstall-mfd.bat.")
            changes[HSI], changes[DEVICE] = current[HSI], current[DEVICE]
        if installed_sa and not prior_sa and not previous:
            raise ValueError("Unrecognized SA installation. Preserve the backup.")
        if prior_sa or previous:
            old_device = current[DEVICE]
            if not r10 and "panel_sha256" in info:
                literal = configured(CONFIG, info.get("ew_config"))
                old_device = old_device.replace(literal, CONFIG, 1)
            device_hash, sa_hash = (R10_DEVICE, R10_SA) if r10 else (R11_DEVICE, R11_SA)
            if previous and previous < 18:
                if dual:
                    raise ValueError("Unexpected radar backups on an older installation.")
                for name, digest in ((CLICK, R12_CLICK), (DYNAMIC, R12_DYNAMIC)):
                    if hashlib.sha256(current[name]).hexdigest() != digest:
                        raise ValueError("Changed legacy cockpit file. Preserve the backup.")
                    changes[name] = current[name]
            if previous in (18, 19, 20, 21):
                if not dual:
                    raise ValueError(f"Missing revision {previous} radar backups.")
                device_hash, sa_hash = {18: (R18_DEVICE, R18_SA), 19: (R19_DEVICE, R19_SA),
                                        20: (R20_DEVICE, R20_SA), 21: (R21_DEVICE, R21_SA)}[previous]
            elif previous == 17:
                device_hash, sa_hash = R17_DEVICE, R17_SA
            elif previous == 16:
                device_hash, sa_hash = R16_DEVICE, R16_SA
            elif previous == 15:
                device_hash, sa_hash = R15_DEVICE, R15_SA
            elif previous == 14:
                device_hash, sa_hash = R14_DEVICE, R14_SA
            elif previous == 13:
                device_hash, sa_hash = R13_DEVICE, R13_SA
            elif previous == 12:
                device_hash, sa_hash = R12_DEVICE, R12_SA
            if (hashlib.sha256(old_device).hexdigest() != device_hash
                    or hashlib.sha256(current[SA]).hexdigest() != sa_hash):
                raise ValueError("Unrecognized SA installation. Preserve the backup.")
            if not restoring:
                raise ValueError("Older SA test detected. Run uninstall-mfd.bat then autoinstall-mfd.bat.")
            changes[DEVICE], changes[SA] = current[DEVICE], current[SA]
            report(f"Removing verified revision {previous or (10 if r10 else 11)}.")
        # Only attach to a panel in the Player Module's own Saved Games profile.
        profile = root.parent.parent.parent
        panel, link = profile / PANEL, profile / LINK
        local_mod = root.parent.name.lower() == "aircraft" and root.parent.parent.name.lower() == "mods"
        use_panel = "panel_sha256" in info if installed else (
            local_mod and profile != loader.parents[2] and panel.is_file() and link.parent.is_dir())
        if not legacy and use_panel:
            if not local_mod or any(p.resolve() != p for p in (panel, link)):
                raise ValueError("Unexpected panel path")
            saved[PANEL] = backup / "NativePanel.lua.bak"
            original[PANEL] = (saved[PANEL] if installed else panel).read_bytes()
            panel_digest = hashlib.sha256(original[PANEL]).hexdigest()
            if installed:
                current[PANEL] = panel.read_bytes()
                if panel_digest != info["panel_sha256"]:
                    raise ValueError("Panel backup changed. Preserve the backup.")
            else:
                config = f"{49152 + secrets.randbelow(16384)} {secrets.token_hex(32)}"
                info.update(panel_sha256=panel_digest, ew_config=config)
            if r10 and link.exists():
                current[LINK] = link.read_bytes()
                if hashlib.sha256(current[LINK]).hexdigest() != info.get("link_sha256"):
                    raise ValueError("Revision 10 link changed. Preserve the backup.")
                files[LINK], changes[LINK], original[LINK] = link, current[LINK], None
            if not prior_sa and not previous and not old_hsi:
                changes[DEVICE] = configured(changes[DEVICE], info.get("ew_config"))
            marker = {None: b"EW panel r22" if old_hsi else b"EW panel r24", 21: b"EW panel r21", 20: b"EW panel r20", 19: b"EW panel r19"}.get(previous, b"EW panel r16")
            # r16 through r18 have the same native panel patch.
            if prior_sa or (previous and previous < 16):
                marker = {13: b"EW panel r13", 14: b"EW panel r14", 15: b"EW panel r15"}.get(previous, b"EW panel r11")
            if r10:
                marker = b"mfd10.link"
            if installed and restoring and marker not in current[PANEL]:
                report("Panel already replaced. Preserving the current native panel.")
            else:
                if r10:
                    changes[PANEL] = patch_panel(original[PANEL], current[PANEL])
                elif old_hsi:
                    changes[PANEL] = patch_panel(original[PANEL], current[PANEL], info["ew_config"], R22_ADAPTER)
                elif previous and previous >= 16:
                    changes[PANEL] = patch_panel(original[PANEL], current[PANEL], info["ew_config"],
                                                 {19: R19_ADAPTER, 20: R20_ADAPTER, 21: R21_ADAPTER}.get(previous, R16_ADAPTER))
                elif prior_sa or (previous and previous < 16):
                    changes[PANEL] = patch_panel(original[PANEL], current[PANEL], info["ew_config"],
                                                 {13: R13_ADAPTER, 14: R14_ADAPTER, 15: R15_ADAPTER}.get(previous, R11_ADAPTER))
                else:
                    changes[PANEL] = configured(patch_panel(original[PANEL]), info["ew_config"])
                files[PANEL] = panel
                report(f"ESM sync using existing client hook: {panel}")
        elif not legacy:
            report("No adjacent native panel. HSI EW will show NO LINK.")
        files[LOADER] = loader
        original[LOADER], changes[LOADER] = data, updated
        if installed:
            if not restoring and current[LOADER] == data and all(
                    current[n] == changes[n] for n in files if n != LOADER):
                report("Verified interrupted installation. Only the original client loader remains.")
                if mode == "check":
                    raise ValueError("Incomplete installation. Run install with DCS client write access.")
                replace(loader, updated)
                if loader.read_bytes() != updated:
                    raise OSError("Loader verification failed. Preserve the backup.")
                report(f"install verified {LOADER}")
                return
            if restoring and b"growlerResolvedInput" not in current[LOADER]:
                # DCS repair/update already removed the hook. Never roll back that update.
                report("HSD hook absent. Preserving the current DCS loader.")
                del files[LOADER], original[LOADER], changes[LOADER]


    if installed:
        for name in files:
            if current[name] != changes[name]:
                raise ValueError(f"Changed since install, refusing to overwrite {name}")
            report(f"verify installed {name} OK")
        if not restoring:
            report("Already installed and verified.")
            return
    else:
        if mode == "check":
            return
        report(f"Checking write access to {loader.parent}")
        probe = loader.with_name(f".growler-{uuid.uuid4().hex}.tmp")
        probe.open("xb").close()
        probe.unlink()
        backup.mkdir()
        try:
            for name, path in saved.items():
                path.write_bytes(original[name])
                if path.read_bytes() != original[name]:
                    raise OSError(f"Backup verification failed: {name}")
                report(f"backup {name}")
            record.write_text(json.dumps(info), encoding="utf-8")
        except OSError:
            for path in [*saved.values(), record]:
                path.unlink(missing_ok=True)
            backup.rmdir()
            raise
    original[DEVICE] = None
    before, after = (changes, original) if restoring else (original, changes)
    done = []
    try:
        # Install the shared hook last and restore it first.
        for name in (reversed(files) if restoring else files):
            path = files[name]
            if (path.read_bytes() if path.exists() else None) != before[name]:
                raise OSError(f"File changed during {mode}: {name}")
            report(f"{mode} writing {path}")
            replace(path, after[name])
            done.append(name)
            if (path.read_bytes() if path.exists() else None) != after[name]:
                raise OSError(f"Write verification failed: {name}")
            report(f"{mode} verified {name}")
    except (OSError, KeyboardInterrupt):
        report(f"rollback {len(done)} file(s)")
        for name in reversed(done):
            replace(files[name], before[name])
            report(f"rollback restored {name}")
        if not restoring:
            for path in [*saved.values(), record]:
                path.unlink()
            backup.rmdir()
        raise
    if restoring:
        for path in [*saved.values(), record]:
            path.unlink(missing_ok=True)
        backup.rmdir()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["check", "install", "remove"])
    parser.add_argument("player", type=Path)
    parser.add_argument("--dcs-root", type=Path)
    args = parser.parse_args()
    try:
        apply(args.player, args.mode, print, args.dcs_root)
    except (OSError, ValueError) as exc:
        print(f"MFD test stopped: {exc}")
        parser.exit(1)
    print(f"MFD test {args.mode} OK: {args.player.resolve()}")
