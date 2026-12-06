"""One-shot client ESM chimes; historical/status replays never produce sound."""
import sys


def play_chime():
    if sys.platform == "win32":
        import winsound
        winsound.PlaySound("SystemAsterisk", winsound.SND_ALIAS | winsound.SND_ASYNC | winsound.SND_NODEFAULT)


class ESMNotifications:
    def __init__(self, play=play_chime):
        self.play = play
        self.identity = None
        self.seen = 0

    def reset(self):
        self.identity = None
        self.seen = 0

    def update(self, status):
        esm = status.get("esm")
        if (not status.get("ready") or status.get("esmSettingsVersion") != 4
                or not isinstance(esm, dict) or not esm.get("eventEpoch")):
            self.reset()
            return
        identity = tuple(status.get(k) for k in ("missionGeneration", "slotId", "unit", "player", "coalition", "commandContext")) + (esm["eventEpoch"],)
        event = esm.get("notification")
        seq = event[0] if isinstance(event, list) and len(event) == 8 and type(event[0]) is int else 0
        if identity != self.identity:
            self.identity, self.seen = identity, seq
            return  # The first snapshot may contain a fix from before joining.
        if seq <= self.seen:
            return
        self.seen = seq
        age = esm.get("missionTime", 0) - event[1]
        if esm.get("sound") == "ON" and esm.get("alerts") != "OFF" and 0 <= age <= 8:
            try:
                self.play()
            except (OSError, RuntimeError):
                pass  # An unavailable Windows audio device must not interrupt EW.
