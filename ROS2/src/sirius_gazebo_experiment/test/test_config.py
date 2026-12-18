import math
from pathlib import Path
import unittest
from xml.etree import ElementTree as ET
from sirius_gazebo_experiment.logic import bridge_twist, control_settings, image_rgb_rows, observer_settings, sample_dt

ROOT=Path(__file__).resolve().parent.parent


class Checks(unittest.TestCase):
    def test_csv_defaults(self):
        p=control_settings(ROOT/"config/ControlParams.csv")
        self.assertEqual((p.radius,p.track,p.wheel_limit),(.08,.5,12.))
        self.assertEqual(observer_settings(ROOT/"config/ObserverParams.csv"),(200.,.25,1.))

    def test_actuator_units(self):
        self.assertEqual(bridge_twist(0,0),(0,0))
        self.assertEqual(bridge_twist(2,2),(.16,0))
        self.assertAlmostEqual(bridge_twist(-1,1)[1],.32)

    def test_max_age(self):
        self.assertTrue(sample_dt(1250000000,1000000000,.25))
        for t,s in ((999999999,1000000000),(1250000001,1000000000),(15,0)):
            self.assertFalse(sample_dt(t,s,.25))

    def test_image_step_and_endianness(self):
        self.assertEqual(image_rgb_rows(1,2,4,"bgr8",b"\x01\x02\x03X\x04\x05\x06X"),
                         b"\x03\x02\x01\x06\x05\x04")
        with self.assertRaises(ValueError): image_rgb_rows(1,1,2,"rgb8",b"XY")

    def test_single_simulation_driver(self):
        robot=ET.parse(ROOT/"worlds/sirius_lab.sdf").find("world/model[@name='sirius']")
        names={x.attrib["name"] for x in robot.findall("joint")}
        self.assertEqual(len(names),6)
        drivers=robot.findall("plugin[@name='gz::sim::systems::DiffDrive']")
        self.assertEqual(len(drivers),1)
        self.assertEqual({x.text for x in list(drivers[0]) if x.tag.endswith("_joint")},names)
        self.assertEqual(drivers[0].findtext("topic"),"/sirius/drive")
        self.assertEqual({x.attrib["name"]:int(x.findtext("update_rate")) for x in robot.findall("link/sensor")},
                         {"imu":200,"nav_left":30,"nav_right":30,"rgb":30})
        lens=robot.find("link/sensor[@name='nav_left']/camera/lens/intrinsics")
        self.assertEqual(float(lens.findtext("fx")),430.)

    def test_camera_pairs(self):
        from sirius_gazebo_experiment.logic import stereo_pair_metrics
        ms=10**6
        ok=stereo_pair_metrics([100*ms,133*ms,166*ms],[101*ms,133*ms,168*ms])
        self.assertEqual(ok['pairs'],3)
        self.assertEqual(ok['max_skew_ms'],2.)
        partial=stereo_pair_metrics([100*ms,133*ms,166*ms],[101*ms,137*ms,168*ms])
        self.assertEqual(partial['pairs'],2)
        self.assertAlmostEqual(partial["pair_fraction"],2/3)

    def test_start_frame_arbitrary_yaw(self):
        from sirius_gazebo_experiment.logic import relative_to_start, route_distance
        a=relative_to_start((4.,9.,.02),math.pi-.1,(5.,9.,.02),-math.pi)
        for x,y in zip(a,(1.,0.,0.,-.1)):
            self.assertAlmostEqual(x,y)
        self.assertAlmostEqual(route_distance(2.,.12,[(0.,0.),(3.,0.)]),.12)
