# Install the pilot client

Use a Windows account that runs DCS. Ask the host which build and aircraft package the mission uses. Extract the complete project archive to a writable folder and keep it there. A fresh setup needs internet access.

## Install the native panel

1. Close DCS. Run **autoinstall.bat** from the project root. Choose the executable and Saved Games profile used by your normal shortcut if prompted.
2. Save an optional controller button or POV direction, or choose **Keep current / Skip**. Change it later with **configure-hotas.bat**.
3. Launch DCS normally. Join the updated server, occupy a Growler slot and press **Ctrl+Shift+J**. Look for **READY** before continuing to [first flight](flight.md).

The installer sets up the local relay with uv and managed Python 3.12. Its scheduled task runs under your Windows account. Drag the title strip to move the panel, drag an edge to scale it, and press **1:1** to reset the size. The DCS GUI cursor works inside the panel.

## Optional CJS cockpit test

Install the native client first. Use a compatible CJS Player Module and Python 3.10 or later. Close DCS. The test changes module files and the shared client input loader. Retain the module backup. Use administrator rights for these launchers if the installation is protected.

1. Remove an existing test with **uninstall-mfd.bat** first. For r7 use that revision's uninstaller. Check for **MFD test remove OK**.
2. Run **autoinstall-mfd.bat**, verify the module and client paths, then look for **MFD test install OK**. The r24 pages use the r18 input hook.
3. Try [HSI entry](cockpit.md) on desktop before VR. If the installer rejects a file, check the module version and earlier patches. Preserve the hash checks.

## Update or remove

Close DCS. Remove the optional test before updating the native panel. Update the checkout with `git pull --ff-only` or extract the matching distribution. Rerun the installers in order. For full removal, run **uninstall-mfd.bat** if applicable, then **uninstall.bat** from the installed checkout.
