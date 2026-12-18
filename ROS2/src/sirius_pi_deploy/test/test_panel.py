"""Standard-library HTTP on ephemeral loopback, with no ROS/serial/camera."""
import http.client
import json
import threading
import time
import unittest
from sirius_pi_deploy.guard import DriveGuard
from sirius_pi_deploy.panel import BoundedHTTP

TOKEN='z'*43
ID='a'*32

class Web(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.guard=DriveGuard()
        cls.s=BoundedHTTP('127.0.0.1',0,TOKEN,cls.guard)
        cls.http=threading.Thread(target=cls.s.serve_forever,kwargs={'poll_interval':.04},daemon=True)
        cls.http.start()
        cls.origin=f'http://127.0.0.1:{cls.s.server_port}'

    @classmethod
    def tearDownClass(cls):
        cls.s.shutdown()
        cls.s.server_close()

    def request(self,action=None,seq=1,token=TOKEN,origin=None,host=None):
        c=http.client.HTTPConnection('127.0.0.1',self.s.server_port,timeout=2)
        if action is None:
            c.request('GET','/')
        else:
            h={'Origin':origin or self.origin,'Content-Type':'application/json','Authorization':'Bearer '+token}
            if host: h['Host']=host
            c.request('POST','/api/control',json.dumps(action),h)
        r=c.getresponse()
        status,body,headers=r.status,r.read(),dict(r.getheaders())
        c.close()
        return status,body,headers

    def test_site_and_wrong_origins_or_token(self):
        status,body,h=self.request()
        self.assertEqual(status,200)
        self.assertIn(b'/app.js',body)
        self.assertIn("frame-ancestors 'none'",h['Content-Security-Policy'])
        q=dict(action='arm',client=ID,seq=1,throttle=0,turn=0,deadman=False)
        self.assertEqual(self.request(q,token='bad')[0],401)
        self.assertEqual(self.request(q,origin='http://192.168.1.2')[0],403)
        self.assertEqual(self.request(q,host='wrong.example')[0],403)

    def test_zero_and_stop_over_real_http(self):
        def ask(action, seq, v=0, hold=False):
            return self.request(dict(action=action,client=ID,seq=seq,throttle=v,turn=0,deadman=hold))
        self.assertEqual(ask('arm',1)[0],200)
        self.assertEqual(ask('sample',2,hold=True)[0],200)
        self.assertEqual(json.loads(ask('sample',3,.6,True)[1])['left'],90)
        self.assertEqual(ask('sample',3,.9,True)[0],409)
        time.sleep(.30)
        self.assertEqual(self.guard.step().left,0)
        self.assertEqual(ask('sample',4,1,True)[0],409)
        self.assertTrue(json.loads(ask('estop',5)[1])['stop_latched'])
        self.assertEqual(ask('arm',6)[0],409)
        self.assertFalse(json.loads(ask('reset',7)[1])['stop_latched'])
        self.assertFalse(self.guard.status()['armed'])

if __name__=='__main__': unittest.main()
