import unittest
from unittest.mock import Mock

from overlay.esm_notifications import ESMNotifications


class ESMNotificationTests(unittest.TestCase):
    def setUp(self):
        self.play=Mock()
        self.alerts=ESMNotifications(self.play)

    def status(self, sequence=0, **extra):
        esm=dict(eventEpoch='mission/receiver1',missionTime=110,alerts='FOCUSED',sound='ON')
        if sequence: esm['notification']=[sequence,108,'FIX_READY','T1','Flap Lid',4,200,50]
        esm.update(extra)
        return dict(ready=True,esmSettingsVersion=4,unit='Growler',slotId='21',player='Alpha',
                    missionGeneration='mission1',coalition=2,esm=esm)

    def test_baseline_never_replays_existing_fix_and_new_fix_chimes_once(self):
        self.alerts.update(self.status(1)); self.play.assert_not_called()
        self.alerts.update(self.status(2)); self.alerts.update(self.status(2))
        self.alerts.update(self.status(1)); self.play.assert_called_once()

    def test_sound_and_alert_preferences_do_not_replay_on_enable(self):
        self.alerts.update(self.status())
        self.alerts.update(self.status(1,sound='OFF'))
        self.alerts.update(self.status(1,sound='ON')); self.play.assert_not_called()
        self.alerts.update(self.status(2,alerts='OFF')); self.play.assert_not_called()
        self.alerts.update(self.status(3)); self.play.assert_called_once()

    def test_old_future_and_unsupported_notifications_are_silent(self):
        self.alerts.update(self.status())
        self.alerts.update(self.status(1,missionTime=130))
        self.alerts.update(self.status(2,missionTime=100))
        state=self.status(3); state['esmSettingsVersion']=3; self.alerts.update(state)
        self.play.assert_not_called()

    def test_reconnect_mission_slot_and_receiver_changes_rebaseline(self):
        for field,value in [('slotId','22'),('player','Bravo'),('missionGeneration','mission2'),('coalition',1),('unit','Other'),('commandContext','new-context')]:
            self.alerts.reset(); self.alerts.update(self.status())
            state=self.status(2); state[field]=value
            self.alerts.update(state)
        self.alerts.reset(); self.alerts.update(self.status())
        self.alerts.update(self.status(2,eventEpoch='mission/receiver2'))
        self.alerts.reset(); self.alerts.update(self.status(3))
        self.play.assert_not_called()

    def test_audio_device_failure_does_not_break_status_updates(self):
        self.play.side_effect=RuntimeError('Audio unavailable')
        self.alerts.update(self.status()); self.alerts.update(self.status(1)); self.alerts.update(self.status(1))
        self.play.assert_called_once()

if __name__=='__main__': unittest.main()
