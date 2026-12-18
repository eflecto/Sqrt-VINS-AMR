"""Observe installed launch through authenticated HTTP and real Jazzy topics."""
import http.client
import json
import struct
import sys
import time
import rclpy
from rclpy.node import Node
from std_msgs.msg import Int16MultiArray,UInt8MultiArray,String

ORIGIN='http://127.0.0.1:8765'
TOKEN=sys.argv[1]
ID='a'*32


def request(path='/api/status',data=None,token=TOKEN):
    c=http.client.HTTPConnection('127.0.0.1',8765,timeout=1)
    if data is None:
        c.request('GET',path)
    else:
        c.request('POST',path,json.dumps(data),
                  {'Origin':ORIGIN,'Authorization':'Bearer '+token,'Content-Type':'application/json'})
    r=c.getresponse()
    status,body=r.status,r.read()
    c.close()
    return status,body


def act(action,seq,v=0,w=0,h=False,token=TOKEN):
    status,b=request('/api/control',dict(action=action,client=ID,seq=seq,throttle=v,turn=w,deadman=h),token)
    return status,json.loads(b)


def ready(f,timeout=5):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        rclpy.spin_once(n,timeout_sec=.015)
        if f(): return
    raise AssertionError('ROS state not reached')


rclpy.init(args=[])
n=Node('sirius_pi_bench_witness')
data={}
def subscribe(key,typ,path):
    n.create_subscription(typ,path,lambda m:data.__setitem__(key,m.data),1)

subscribe('cmd',Int16MultiArray,'/sirius_pi/command')
subscribe('status',String,'/sirius_pi/status')
for ch in ['uart0','uart2','uart3']: subscribe(ch,UInt8MultiArray,'/sirius_pi/'+ch+'/preview')
neutral=bytes.fromhex('cdab00000000cdab')
try:
    for i in range(100):
        try:
            status,b=request('/')
            assert status==200 and b'/app.js' in b
            break
        except OSError:
            time.sleep(.05)
    else: raise AssertionError('installed HTTP launch unreachable')
    ready(lambda: bool(data.get('status')) and bytes(data.get('uart3',[]))==neutral)
    assert json.loads(data['status'])['mode']=='preview'
    assert list(data['cmd'])==[0,0]
    assert act('arm',1,token='wrong')[0]==401
    assert act('arm',1)[0]==200
    assert act('sample',2,h=True)[0]==200
    assert act('sample',3,.65,.25,True)[0]==200
    desired=(135,60)
    check=0xabcd ^ desired[0] ^ desired[1]
    expected=struct.pack('<HhhH',0xabcd,*desired,check)
    ready(lambda:list(data['cmd'])==list(desired) and
          all(bytes(data.get(ch,[]))==expected for ch in ['uart0','uart2','uart3']),.21)
    t=time.monotonic()
    ready(lambda:list(data['cmd'])==[0,0] and json.loads(data['status'])['state']=='deadman_timeout',.75)
    stopped=time.monotonic()-t
    assert act('sample',4,1,h=True)[0]==409
    assert act('arm',5)[0]==200
    assert act('sample',6,h=True)[0]==200
    assert act('sample',7,.5,h=True)[0]==200
    ready(lambda:list(data['cmd'])==[75,75],.21)
    assert act('release',8)[0]==200
    ready(lambda:list(data['cmd'])==[0,0],.14)
    assert act('estop',9)[1]['stop_latched']
    assert act('arm',10)[0]==409
    assert not act('reset',11)[1]['stop_latched']
    ready(lambda:all(bytes(data.get(ch,[]))==neutral for ch in ['uart0','uart2','uart3']),.3)
    assert list(data['cmd'])==[0,0]
    print(json.dumps(dict(result='PASS',launch='sirius_pi_deploy pi.launch.py',mode='preview',
          exact_three_uart_preview_frames=True,timeout_witness_wall_s=stopped,
          zero_after_release=True,estop_latched=True,rearm_rejected=True,
          physical_ports_opened=False,topics=sorted(data))))
finally:
    n.destroy_node()
    rclpy.shutdown()
