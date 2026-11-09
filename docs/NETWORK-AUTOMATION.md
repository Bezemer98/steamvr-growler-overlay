# Growler network automation

Install the dedicated hook and mission with `autoinstall-server.bat`.
DCS loads the server hook on its normal launch and the mission trigger
loads the adapter. A former Growler bridge task owned by the checkout is
removed during the update. Stop any separately started old bridge from
its own console before migrating.

On a pilot PC, `autoinstall.bat` registers `Growler-DCS-Client` for the
current Windows account. The task watches the configured executable and
starts the authenticated loopback relay while DCS runs. The panel uses
the multiplayer session that DCS joined. If you use an explicit `-w`,
its value must match the installed profile.

The logs are `config\growler-client.local.log` and
`config\growler-client.local.runtime.log`. If there is no log, inspect
the task's last run result. If the supervisor is waiting for DCS, compare
its configured executable with the path in the running DCS process.
If the relay is running, open the panel and read its link status.

See [installation and acceptance](DCS-SESSION.md) for repair and uninstall.
