import math
import unittest
from sirius_control_experiment.model import Command, Params, Route, compose_base, propagate, recent, wheel_law
from sirius_control_experiment.offline import run


class Controls(unittest.TestCase):
    def test_straight_analytic(self):
        c=wheel_law(0,0,0,.25)
        self.assertAlmostEqual(c.right,.25/.08)
        self.assertAlmostEqual(c.left,c.right)

    def test_yaw_and_lateral_signs(self):
        for y,sign in ((.1,-1),(-.1,1)):
            c=wheel_law(0,y,0,.2)
            self.assertGreater(sign*(c.right-c.left),0)

    def test_curvature(self):
        c=wheel_law(0,0,.1,.4)
        self.assertAlmostEqual(.08*(c.right-c.left)/.5,.04)
        self.assertAlmostEqual(.08*(c.right+c.left)/2,.4)

    def test_ratio_limit(self):
        a=wheel_law(.4,.7,.3,.7,p=Params(wheel_limit=1000))
        b=wheel_law(.4,.7,.3,.7,p=Params(wheel_limit=2))
        self.assertAlmostEqual(max(abs(b.left),abs(b.right)),2)
        self.assertAlmostEqual(a.right*b.left,b.right*a.left)

    def test_invalid(self):
        for c in (wheel_law(math.nan,0,0,1),wheel_law(math.pi/2,0,0,1),
                  wheel_law(0,0,0,1,(0,1,0)),wheel_law(0,0,0,0)):
            self.assertEqual((c.right,c.left),(0,0))

    def test_stamp(self):
        self.assertTrue(recent(1,.751))
        for s in (.74,1.1,math.nan):
            self.assertFalse(recent(1,s))

    def test_bad_route(self):
        with self.assertRaises(ValueError): Route([(0,0,0,1)]*2)
        with self.assertRaises(ValueError): Route([(0,0,0,-1),(1,0,0,1)])

    def test_goal_latched(self):
        r=Route([(0,0,0,.3),(.8,0,0,.3)])
        for p in ((.79,0,0),(0,0,0)):
            self.assertEqual(r.command(p).status,"goal")

    def test_transform(self):
        h=math.sqrt(.5)
        v,q=compose_base((3,5,7),(0,0,h,h),(1,0,.2),(0,0,-h,h))
        self.assertAlmostEqual(v[0],3)
        self.assertAlmostEqual(v[1],6)
        self.assertAlmostEqual(v[2],7.2)
        self.assertAlmostEqual(abs(q[3]),1)
        with self.assertRaises(ValueError): compose_base((0,0,0),(0,0,0,0),(0,0,0),(0,0,0,1))

    def test_heading_wrap(self):
        a=wheel_law(.05,0,0,.4)
        b=wheel_law(.05+2*math.pi,0,0,.4)
        self.assertAlmostEqual(a.right,b.right)
        self.assertAlmostEqual(a.left,b.left)

    def test_turning_plant(self):
        pose=propagate((0,0,0),Command(1,-1),.1)
        self.assertAlmostEqual(pose[0],0)
        self.assertGreater(pose[2],0)

    def test_offline_closed_loop(self):
        d=run()
        self.assertEqual(d["status"],"goal")
        self.assertLessEqual(d["goal_error_m"],.04)
        self.assertEqual(d["last_right_left_rad_s"],[0,0])

    def test_firmware_channels(self):
        from sirius_control_experiment.model import firmware_channels
        self.assertEqual(firmware_channels(Command(2*math.pi,-math.pi),60),(-500,1000))
        with self.assertRaises(ValueError): firmware_channels(Command(),0)
