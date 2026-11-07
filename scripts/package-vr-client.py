"""Build the VR client from an explicit list; never include local credentials."""
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


def main():
    root = Path(__file__).resolve().parents[1]
    profile = json.loads((root / "config/connection.lan.json").read_text(encoding="utf-8"))
    if any(profile.get(key) for key in ("token", "pair_code", "ucid")):
        raise ValueError("The shared LAN profile must not contain pilot credentials")
    files = [(path, path.relative_to(root).as_posix())
             for path in sorted((root / "overlay").glob("*.py"))]
    for name in ("requirements.txt", "config/connection.lan.json",
                 "dcs/Growler_VR_MouseGate.lua", "scripts/install-vr-mouse-gate.ps1",
                 "dcs/Growler_NativePanel.lua", "dcs/Growler_NativePanel.dlg",
                 "dcs/Growler_NativeTheme.lua",
                 "dcs/Growler_JetUpload.lua",
                 "dcs/Growler_JetExport.lua",
                 "dcs/Growler_TacticalMap.lua", "dcs/Growler_MapRenderer.lua", "dcs/Growler_MapBackground.lua", "dcs/Growler_MapPixel.png",
                 "scripts/install-native-panel.ps1", "scripts/install-network-automation.ps1",
                 "scripts/growler-task.ps1"):
        files.append((root / name, name))
    for path in sorted((root / "dcs/vendor/dcs-dtc").glob("*")):
        if path.is_file():
            files.append((path, path.relative_to(root).as_posix()))
    # Keep the package's existing entry-point guides, plus docs at their repo
    # paths so relative links in the guides continue to resolve.
    for path in sorted((root / "docs").glob("*.md")):
        files.append((path, "docs/" + path.name))
    for name in ("ui-preview-operate.png", "ui-preview-emitters.png", "ui-preview-map.png", "ui-preview-hsd-expanded.png"):
        files.append((root / "docs" / name, "docs/" + name))
        files.append((root / "docs" / name, name))
    for name in ("CLIENT-INSTALL.md", "NATIVE-DCS-PANEL.md", "UI-REDESIGN.md", "TACTICAL-MAP.md",
                 "VR-KNEEBOARD-UPDATE.md", "VR-MOUSE-CONTROLS.md", "FA18-SEND-TO-JET.md", "MISSION-SCRIPT-VERSIONS.md",
                 "NETWORK-AUTOMATION.md"):
        files.append((root / "docs" / name, name))
    output = root / "dist" / "Growler-VR-client-LAN.zip"
    output.parent.mkdir(exist_ok=True)
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        for source, destination in files:
            archive.write(source, destination)
    print(f"Built {output} ({len(files)} files)")


if __name__ == "__main__":
    main()
