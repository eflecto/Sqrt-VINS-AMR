import json
import os
from pathlib import Path
import stat
import tempfile
import unittest
from sirius_pi_deploy.guard import DriveGuard, command
from sirius_pi_deploy.bench import FIRMWARE, CHECKS, BenchPorts, parse_bench
from sirius_pi_deploy.panel import load_token

A,B=('a'*32,'b'*32)

def req(action,seq,client=A,deadman=False,v=0,w=0):
    return dict(action=action,client=client,seq=seq,throttle=v,turn=w,deadman=deadman)


class DriveTest(unittest.TestCase):
    def setUp(self):
        self.t=1.
        self.g=DriveGuard(clock=lambda:self.t)

    def motion(self):
        self.assertTrue(self.g.handle(req('arm',1)))
        self.assertTrue(self.g.handle(req('sample',2,deadman=True)))
        self.assertTrue(self.g.handle(req('sample',3,deadman=True,v=.9,w=.5)))
        self.assertEqual((self.g.step().left,self.g.step().right),(150,43))

    def test_start_is_zero(self):
        self.assertEqual(self.g.step().left,0)
        self.assertFalse(self.g.step().armed)
        self.assertFalse(self.g.handle(req('sample',1,deadman=True,v=1)))

    def test_neutral_before_nonzero(self):
        self.g.handle(req('arm',1))
        self.assertFalse(self.g.handle(req('sample',2,deadman=True,v=1)))
        self.assertFalse(self.g.step().armed)
        self.assertEqual(self.g.step().state,'neutral_required')

    def test_release_and_replay(self):
        self.motion()
        self.assertTrue(self.g.handle(req('release',4)))
        self.assertFalse(self.g.handle(req('arm',1)))
        self.assertFalse(self.g.handle(req('sample',3,deadman=True,v=1)))
        self.assertEqual((self.g.step().left,self.g.step().right),(0,0))

    def test_250ms_without_input(self):
        self.motion()
        self.t+=.249
        self.assertTrue(self.g.step().armed)
        self.t+=.002
        self.assertEqual(self.g.step().state,'deadman_timeout')
        self.assertEqual(self.g.step().left,0)
        self.assertFalse(self.g.handle(req('sample',4,deadman=True,v=1)))

    def test_another_client_cannot_take_over(self):
        self.motion()
        self.assertFalse(self.g.handle(req('arm',1,B)))
        self.assertFalse(self.g.handle(req('sample',2,B,True,-1,0)))
        self.assertEqual(self.g.step().left,150)

    def test_stop_from_other_tab_latches(self):
        self.motion()
        self.assertTrue(self.g.handle(req('estop',1,B)))
        self.assertTrue(self.g.step().latched)
        self.assertFalse(self.g.handle(req('arm',4)))
        self.assertTrue(self.g.handle(req('reset',2,B)))
        self.assertFalse(self.g.step().armed)
        self.assertEqual(self.g.step().left,0)
        self.assertTrue(self.g.handle(req('arm',5)))
        self.assertEqual(self.g.step().left,0)

    def test_later_stop_blocks_delayed_prior_reset(self):
        self.assertTrue(self.g.handle(req('estop',3)))
        self.assertFalse(self.g.handle(req('reset',2)))
        self.assertTrue(self.g.step().latched)

    def test_loss_of_control_loop_needs_rearm(self):
        self.motion()
        self.g.timer_gap()
        self.assertEqual(self.g.step().state,'control_timer_gap')
        self.assertFalse(self.g.handle(req('sample',4,deadman=True,v=1)))

    def test_actual_requires_healthy_camera_and_hardware(self):
        g=DriveGuard('lifted_bench',clock=lambda:self.t)
        self.assertFalse(g.handle(req('arm',1)))
        g.hardware(True)
        self.assertFalse(g.handle(req('arm',2)))
        g.nav(True)
        self.assertTrue(g.handle(req('arm',3)))
        g.handle(req('sample',4,deadman=True))
        g.handle(req('sample',5,deadman=True,v=.5))
        self.assertGreater(g.step().left,0)
        g.nav(False)
        self.assertFalse(g.step().armed)
        self.assertEqual(g.step().left,0)
        g.nav(True)
        self.assertFalse(g.handle(req('sample',6,deadman=True,v=.5)))

    def test_json_format_is_strict(self):
        for k,bad in [('seq',True),('seq',-1),('throttle',float('nan')),('turn',1.01),('client','short'),('deadman',1)]:
            req0=req('sample',1); req0[k]=bad
            with self.assertRaises(ValueError): command(req0)


class PortDouble:
    def __init__(self,path,*_):
        self.path=path
        self.is_open=False
        self.history=[]
        self.error=False
    def open(self): self.is_open=True
    def close(self): self.is_open=False
    def send(self,l,r):
        self.history.append((l,r))
        if self.error: raise OSError('injected')


def wiring():
    return dict(firmware=FIRMWARE,watchdog_ms=250,checks=dict.fromkeys(CHECKS,True),
        wiring=[dict(channel=f'uart{i}',axle=ax,port=f'/dev/ttyAMA{i}',left_sign=sgn,right_sign=1)
                for i,ax,sgn in [(0,'front',1),(2,'middle',-1),(3,'rear',1)]])


class WiringTest(unittest.TestCase):
    def test_fixture_empty_and_duplicates_fail(self):
        invalid=Path(__file__).parents[1]/'tools/bench.example.json'
        with self.assertRaises(ValueError): parse_bench(json.loads(invalid.read_text()))
        q=wiring(); q['wiring'][1]['port']=q['wiring'][0]['port']
        with self.assertRaises(ValueError): parse_bench(q)

    def test_wrong_firmware_and_no_watchdog_fail(self):
        q=wiring(); q['firmware']=FIRMWARE.replace('SPD_MODE','TRQ_MODE')
        with self.assertRaises(ValueError): parse_bench(q)
        for t in (0,301):
            q=wiring(); q['watchdog_ms']=t
            with self.assertRaises(ValueError): parse_bench(q)

    def test_each_controller_gets_pair_and_any_error_stops_all(self):
        w=parse_bench(wiring())
        b=BenchPorts(w,PortDouble); b.open()
        self.assertTrue(b.write(80,30))
        self.assertEqual([p.history[-1] for p in b.ports],[(80,30),(-80,30),(80,30)])
        b.ports[1].error=True
        self.assertFalse(b.write(100,80))
        self.assertEqual([p.history[-1] for p in b.ports],[(0,0),(0,0),(0,0)])
        self.assertFalse(any(p.is_open for p in b.ports))
        with self.assertRaises(OSError): b.open()

    def test_token_file_permissions_and_symlink(self):
        with tempfile.TemporaryDirectory() as where:
            a=Path(where)/'secret'
            a.write_text('a'*43)
            a.chmod(0o644)
            with self.assertRaises(ValueError): load_token(a)
            a.chmod(0o600)
            self.assertEqual(load_token(a),'a'*43)
            b=Path(where)/'symlink';b.symlink_to(a)
            with self.assertRaises(OSError): load_token(b)


if __name__=='__main__': unittest.main()
