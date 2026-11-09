# Sharing the project between ServerPC and pilot PCs

Clone the repository into a dedicated folder, then run
`autoinstall.bat` on a pilot PC or `autoinstall-server.bat` on ServerPC.
See [installation](DCS-SESSION.md) for the required DCS state and profiles.

For subsequent updates, close DCS and run `git pull --ff-only` in the
checkout, then rerun the appropriate installer. Local relay keys, logs,
backup files and Python environments stay local.

To update a specific server mission, pass `-Mission "C:\path\mission.miz"`
to `autoinstall-server.bat`. The updater keeps a backup of the mission and
the previous hook.
