"""GX12 field switches. Never block the serial reader on systemd or disk flush."""
from pathlib import Path
import subprocess
import time


class UnitJob:
    def __init__(self, unit):
        self.unit = unit
        self.process = None
        self.request = None
        self.applied = None
        self.retry_at = 0.

    def reconcile(self, desired):
        if self.process is not None:
            code = self.process.poll()
            if code is None:
                return
            self.applied = self.request if code == 0 else None
            self.retry_at = time.monotonic() + (1. if code else 0.)
            self.process = None
        if desired and desired != self.applied and time.monotonic() >= self.retry_at:
            self.request = desired
            self.applied = None
            self.process = subprocess.Popen(['systemctl', '--user', desired, self.unit])


class FieldSwitches:
    HIGH = 1632  # 1900 us on EdgeTX
    LOW = 352    # 1100 us

    def __init__(self, runtime, motor_unit='sirius-field-motors', record_unit='sirius-d435i-record'):
        self.motor = UnitJob(motor_unit)
        self.recorder = UnitJob(record_unit)
        self.inhibit = Path(runtime) / 'sirius-ch8-inhibit'
        self.locked = self.inhibit.exists()
        self.status = Path(runtime) / 'sirius-record-status'
        self.finish = False

    def update(self, channels, valid):
        if valid and channels[6] >= self.HIGH:
            self.finish = True
        self.recorder.reconcile('stop' if self.finish else None)
        if valid and channels[6] <= self.LOW and self.recorder.applied == 'stop':
            # Rearm only the switch. Starting another capture requires an explicit start.
            self.finish = False
            self.recorder.applied = None

        if valid and channels[7] >= self.HIGH and not self.locked:
            self.inhibit.touch()
            self.locked = True
        desired = None
        if self.locked:
            desired = 'start' if valid and channels[7] <= self.LOW else 'stop'
        self.motor.reconcile(desired)
        if desired == 'start' and self.motor.applied == 'start':
            self.inhibit.unlink(missing_ok=True)
            self.locked = False

    def recording_label(self):
        try:
            label = self.status.read_text().strip()
        except FileNotFoundError:
            label = 'REC WAIT'
        if self.finish:
            if self.recorder.applied != 'stop':
                return 'REC SAVING'
            return 'REC SAVED' if label == 'REC SAVED' else 'REC NO SAVE'
        return label
