"""Explicit lifted bench UART only. No automatic actuator start or reconnect."""
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import stat
import subprocess

FIRMWARE = 'hoverboard4/VARIANT_USART/TANK_STEERING/FOC_CTRL/SPD_MODE'
LOGICAL = {'uart0','uart2','uart3'}
AXLES = {'front','middle','rear'}
CHECKS = {'wheels_clear','physical_cutoff_ready','firmware_timeout_measured',
          'roles_signs_levels_verified','single_uart_owner'}
DEV = re.compile(r'/dev/(?:tty(?:AMA|USB|ACM|S)[0-9]+|serial/(?:by-id|by-path)/[A-Za-z0-9_:.+@-]+)')


@dataclass(frozen=True)
class Wiring:
    channel: str
    axle: str
    port: str
    left_sign: int
    right_sign: int


def parse_bench(conf):
    if (not isinstance(conf, dict) or set(conf)!= {'firmware','watchdog_ms','checks','wiring'}
            or conf['firmware']!=FIRMWARE or type(conf['watchdog_ms']) is not int
            or not 1<=conf['watchdog_ms']<=300 or not isinstance(conf['checks'],dict)
            or set(conf['checks'])!=CHECKS or any(x is not True for x in conf['checks'].values())):
        raise ValueError('lifted bench manifest is incomplete; no port will be opened')
    ports = conf['wiring']
    if not isinstance(ports,list) or len(ports)!=3:
        raise ValueError('confirm exactly 3 separately wired controllers')
    out=[]
    for o in ports:
        if (not isinstance(o,dict) or set(o)!={'channel','axle','port','left_sign','right_sign'}
                or not isinstance(o['port'],str) or not DEV.fullmatch(o['port'])
                or not isinstance(o['channel'],str) or not isinstance(o['axle'],str)
                or type(o['left_sign']) is not int or o['left_sign'] not in (-1,1)
                or type(o['right_sign']) is not int or o['right_sign'] not in (-1,1)):
            raise ValueError('unknown device mapping or sign; no actuation')
        out.append(Wiring(**o))
    if {x.channel for x in out}!=LOGICAL or {x.axle for x in out}!=AXLES or len({x.port for x in out})!=3:
        raise ValueError('logical channel, axle or device collision')
    return tuple(out)


def read_local_bench(path):
    if os.environ.get('SIRIUS_CONFIRM_LIFTED_BENCH') != 'YES':
        raise ValueError('set explicit SIRIUS_CONFIRM_LIFTED_BENCH=YES only with wheels clear')
    if not path:
        raise ValueError('physical device mapping required')
    f = Path(path).expanduser().resolve(strict=True)
    mode = f.stat()
    if not stat.S_ISREG(mode.st_mode) or mode.st_uid!=os.getuid() or mode.st_mode&0o077 or mode.st_size>8192:
        raise ValueError('bench manifest must be private, user-owned and <=8 KiB')
    wiring=parse_bench(json.loads(f.read_text(encoding='utf-8')))
    # The documented old service actively writes to UART. Do not stop someone
    # else's service implicitly. Existing consent to this profile is not consent
    # to switch device ownership. Single-owner check also applies outside systemd.
    probe=subprocess.run(['systemctl','--user','show','sirius-field-motors.service',
                          '--property=ActiveState','--value'],
                         capture_output=True,text=True,timeout=2,check=False)
    if probe.returncode or probe.stdout.strip() not in ('inactive','failed'):
        raise ValueError('cannot prove old sirius-field-motors service is inactive')
    names=[]
    for w in wiring:
        s=Path(w.port).stat()
        if not stat.S_ISCHR(s.st_mode):
            raise ValueError('physical UART must resolve to an actual character device')
        names.append(s.st_rdev)
    if len(set(names))!=3:
        raise ValueError('two configured UART aliases resolve to the same device')
    return wiring


class BenchPorts:
    def __init__(self,wiring,factory=None):
        if factory is None:
            from sirius_motors.serial_link import SerialLink
            factory=SerialLink
        self.wiring=wiring
        self.ports=[factory(x.port,115200,.005) for x in wiring]
        self.fault=False
        self.ready=False

    def open(self):
        if self.fault:
            raise OSError('UART fault is latched; restart explicitly')
        try:
            for p in self.ports: p.open()
            for p in self.ports: p.send(0,0)
            self.ready=True
        except (OSError,ValueError):
            self.fault=True
            self.stop()
            raise

    def write(self,left,right):
        if not self.ready or self.fault:
            return False
        try:
            for w,p in zip(self.wiring,self.ports):
                p.send(w.left_sign*left,w.right_sign*right)
            return True
        except (OSError,ValueError):
            self.fault=True
            self.stop()
            return False

    def stop(self):
        self.ready=False
        for p in self.ports:
            if not p.is_open:
                continue
            try:
                p.send(0,0)
            except (OSError,ValueError):
                self.fault=True
            try:
                p.close()
            except (OSError,ValueError):
                self.fault=True
