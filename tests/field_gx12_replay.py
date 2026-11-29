"""Run on the Pi in a private ROS domain with temporary systemd units and PTYs."""
import os
from pathlib import Path
import pty
import runpy
import signal
import struct
import subprocess
import sys
import time

import rclpy
import yaml
from diagnostic_msgs.msg import DiagnosticArray
from sirius_rc.crsf_reader_node import CrsfNode
from sirius_rc.crsf_telemetry import crc8, status_frame
from sirius_rc.field_switches import FieldSwitches


root = Path.cwd()
home = Path.home()
source = Path(sys.argv[2]).resolve()
assert int(os.environ['ROS_DOMAIN_ID']) == 85
motor = 'sirius-gx12-test-motors'
record = 'sirius-gx12-test-record'


def simulate_camera():
    # Substitute only rs_launch. Use the installed recorder, real stop signal,
    # rosbag2 writer, split validation, final metadata and sync.
    ns = runpy.run_path(str(home/'bin/sirius-record'))
    ns['run_capture'].__globals__['STATUS'] = root/'sirius-record-status'
    popen = subprocess.Popen
    def launch(args, *a, **kw):
        if args[:2] == ['ros2', 'launch']:
            args = ['ros2', 'bag', 'play', str(source), '--loop', '--delay', '2']
        return popen(args, *a, **kw)
    subprocess.Popen = launch
    ns['run_capture']()


if sys.argv[1] == 'camera':
    simulate_camera()
    sys.exit()


assert not os.getenv('SIRIUS_FIELD_SWITCHES')
runtime = Path(os.environ['XDG_RUNTIME_DIR'])/'systemd/user'
runtime.mkdir(parents=True, exist_ok=True)
config = yaml.safe_load((home/'sirius_ws/src/sirius_motors/config/motors.yaml').read_text())
config['motor_uart_node']['ros__parameters'].update(ports=[str(root/'wheel')], dry_run=False)
(root/'motor.yaml').write_text(yaml.safe_dump(config))
units = {motor: f'{home}/sirius_ws/install/sirius_motors/lib/sirius_motors/motor_uart_node --ros-args --params-file {root}/motor.yaml',
         record: f'/usr/bin/python3 {Path(__file__).resolve()} camera {source}'}
for unit, command in units.items():
    (runtime/(unit+'.service')).write_text(
        f'[Service]\nWorkingDirectory={root}\nEnvironment=ROS_DOMAIN_ID=85 ROS_LOCALHOST_ONLY=1\n'
        f"ExecStart=/bin/bash -c 'source /opt/ros/jazzy/setup.bash && "
        f"source {home}/sirius_ws/install/setup.bash && exec {command}'\n"
        f'KillMode=mixed\nKillSignal={"SIGINT" if unit == motor else "SIGTERM"}\nTimeoutStopSec=120\n')


def ctl(*args, check=True):
    return subprocess.run(['systemctl','--user',*args],check=check,stdout=subprocess.DEVNULL).returncode


def new_port(path):
    master, slave = pty.openpty()
    path.unlink(missing_ok=True)
    path.symlink_to(os.ttyname(slave))
    os.set_blocking(master, False)
    return master, slave


radio, radio_slave = new_port(root/'receiver')
wheel, wheel_slave = new_port(root/'wheel')
rclpy.init(args=['--ros-args','-p',f'port:={root}/receiver'])
node = CrsfNode()
node.field = FieldSwitches(root, motor, record)
channels = [992]*16
channels[6:8] = [172,172]
quality = 100
telemetry = bytearray()
last = None
drive_status = None


def read_diagnostics(msg):
    global drive_status
    for item in msg.status:
        if item.name == 'motor_uart_node':
            drive_status = item.message


node.create_subscription(DiagnosticArray, '/diagnostics', read_diagnostics, 10)


def frame(kind, payload):
    content = bytes([kind])+payload
    return bytes([0xc8,len(content)+1])+content+bytes([crc8(content)])


def pump():
    global last
    packed = sum(v << (11*i) for i,v in enumerate(channels))
    os.write(radio,frame(0x16,packed.to_bytes(22,'little'))+
             frame(0x14,bytes([45,45,quality,0,0,0,0,0,0,0])))
    rclpy.spin_once(node,timeout_sec=.007)
    for fd in (radio,wheel):
        if fd is None:
            continue
        try:
            data = os.read(fd,8192)
        except BlockingIOError:
            continue
        if fd == radio:
            telemetry.extend(data)
        else:
            for i in range(len(data)-7):
                start,l,r,ck = struct.unpack_from('<HhhH', data, i)
                if start == 0xabcd and ck == (start ^ l ^ r) & 65535:
                    last = (l,r)
    time.sleep(.008)


def until(desc, condition, seconds=12):
    end = time.monotonic()+seconds
    while time.monotonic()<end:
        pump()
        if condition():
            print('PASS',desc,flush=True)
            return
    raise AssertionError((desc,last,node.field.recording_label()))


try:
    ctl('daemon-reload')
    ctl('start',motor,record)
    until('neutral acknowledged and zero wheel packets', lambda:last==(0,0) and drive_status=='ready')
    for n in (172,992,1811):
        channels[5] = n
        channels[2] = 1811
        last = None
        until(f'CH6 {n} manual full forward',lambda:last==(1000,1000))
    until('REC ON on CRSF wire',lambda:status_frame('REC ON') in telemetry,60)
    channels[7] = 1811
    until('CH8 motor service stopped and final UART zero',
          lambda:node.field.motor.applied=='stop' and last==(0,0))
    assert ctl('is-active','--quiet',record,check=False)==0
    quality = 0
    channels[6:8] = [1811,172]
    for _ in range(70): pump()
    assert not node.field.finish and node.field.locked
    print('PASS invalid link cannot stop recording or release emergency',flush=True)
    channels[6] = 172
    quality = 100
    last = None
    until('CH8 released with throttle held, UART zero',lambda:node.field.motor.applied=='start' and last==(0,0))
    until('restarted node receives live RC and requires neutral',lambda:drive_status=='neutral_required')
    channels[2] = 992
    until('neutral acknowledged after emergency',lambda:drive_status=='ready')
    channels[2] = 1811
    until('manual recovery after neutral',lambda:last==(1000,1000))
    os.close(wheel); os.close(wheel_slave); wheel=None
    (root/'wheel').unlink()
    bag = root/'stereo-imu'
    size_before = sum(p.stat().st_size for p in bag.glob('*.mcap'))
    for _ in range(150): pump()
    assert sum(p.stat().st_size for p in bag.glob('*.mcap'))>size_before
    wheel,wheel_slave = new_port(root/'wheel')
    last = None
    until('motor hub reattached with throttle held, UART zero',lambda:last==(0,0))
    until('reopened UART requires neutral',lambda:drive_status=='neutral_required')
    channels[2]=992
    until('neutral acknowledged after hotplug',lambda:drive_status=='ready')
    channels[2]=1811
    until('manual recovery after hub reconnect, recorder still running',lambda:last==(1000,1000))
    channels[2]=992
    channels[6]=1811
    until('CH7 confirmed REC SAVED on CRSF wire',lambda:status_frame('REC SAVED') in telemetry,100)
    assert (bag/'metadata.yaml').exists() and ctl('is-active','--quiet',motor,check=False)==0
    channels[6]=172
    for _ in range(100): pump()
    assert ctl('is-active','--quiet',record,check=False)!=0
    print('PASS recorder stayed closed after CH7 release; Pi and motor service running',flush=True)
finally:
    ctl('stop',motor,record,check=False)
    for unit in units:
        (runtime/(unit+'.service')).unlink(missing_ok=True)
    ctl('daemon-reload')
    node.close_device();node.destroy_node();rclpy.try_shutdown()
