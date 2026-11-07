# Sharing the project between the server and VR PC

Use a private GitHub repository as the shared source. Source changes are pushed
from the server and pulled on the VR PC. The server key, pilot credentials,
virtual environments, backups and generated ZIPs stay local and are ignored.
`config/connection.lan.json` contains the LAN endpoint and public certificate
fingerprint only, so both PCs can use the same tracked profile.

## First clone on the VR PC

Once the private GitHub repository is created, clone its URL to a new folder
such as `C:\GrowlerVR-Git`. Do not clone over the existing nonempty C:\GrowlerVR.

```powershell
git clone https://github.com/Bezemer98/steamvr-growler-overlay.git C:\GrowlerVR-Git
cd C:\GrowlerVR-Git
uv venv .venv-client
uv pip install --python .\.venv-client\Scripts\python.exe -r requirements.txt
```

To retain your pilot credential, copy only your own private
`config\connection.lan.pilot.local.json` from the old client folder to the new
clone's config folder. This file is ignored by Git. Alternatively, let the new
client generate credentials. Do not copy another
pilot's credential file or the server's config/private folder.

Install the native hook and relay supervisor from the new clone:

```powershell
.\scripts\install-native-panel.ps1 -DcsExecutable 'C:\path\to\DCS.exe'
```

## Subsequent updates on the VR PC

Close DCS first, then from the clone:

```powershell
git pull --ff-only
uv pip install --python .\.venv-client\Scripts\python.exe -r requirements.txt
```

Rerun the native installer, then start DCS normally. Git updates the code without replacing
ignored credentials or the virtual environment. If pull reports local changes,
inspect them rather than resetting or discarding files.

## Server updater

On the server PC, close DCS Server and double-click `update-dcs-server.bat` in
the checkout. It runs `git pull --ff-only`, backs up the installed Growler hook,
installs its current version and stages the current mission script under
`Saved Games\DCS.release_server\Scripts\GrowlerAEA`. Other hooks, credentials,
autoexec.cfg and manual bridge processes are preserved. The updater pauses its
own supervisor during the update. If DCS is
running, it asks you to close it and verifies that it exited.

To also replace the existing embedded Growler script in a mission:

```powershell
.\update-dcs-server.bat -Mission "C:\DCS missions\Operation.miz"
```

This creates a timestamped `.miz.*.bak` beside the mission, recognizes the
supplied gameplay script by its contents and replaces exactly that archive
member. Unrelated mission files and triggers are preserved. An unknown or
ambiguous mission fails before hook installation; use Mission Editor for it.
Run again for each mission that uses Growler, with `-SkipPull` if the checkout
was already updated.

Without `-Mission`, the updater prints **MISSION ACTION REQUIRED**: reselect
the staged Lua file in the mission's DO SCRIPT FILE action and save it. Copying
a Lua file alone does not update a script already embedded in a `.miz`.

For another Saved Games profile, add `-DcsProfile "C:\path\DCS.server"`.
`-NoPrompt` fails immediately if DCS is running, for scripted invocation of the
PowerShell helper. The batch launcher pauses at the end so results stay visible.

Afterward start DCS Server, load the updated mission and check `dcs.log` for
`Mission sandbox/API round trip verified`. Confirm the live adapter version
beside HEAT in the panel matches the updater's installed version; see
[mission-script version management](MISSION-SCRIPT-VERSIONS.md).
For the first installation, pass `-DcsExecutable` to register the bridge
supervisor. See [network automation](NETWORK-AUTOMATION.md).

## Server development

Review changed files, commit a tested change, and push to the private repository:

```powershell
git status
git add <changed-source-files>
git commit -m "Describe the change"
git push
```

Editing a tracked hook does not automatically update the installed DCS copy.
Back up and copy it into the dedicated server's Scripts/Hooks folder and restart
DCS when needed. Client-only changes do not require a server restart.

GitHub authentication and repository access must be configured on each PC.
Repository visibility is private on GitHub; local Git alone does not create or
publish a GitHub repository.

## Server deployment preference

For updates that change the server hook or embedded mission adapter, prepare the
backup and update first. If DCS Server is running, prompt the user to close it
and wait for confirmation; do not stop it automatically. Verify the process has
exited, install the update, restart DCS Server, and check the mission/API startup
diagnostic. If it is already stopped, proceed with the prepared installation.
The updater coordinates its registered bridge supervisor. Manually started
bridges remain independent.
