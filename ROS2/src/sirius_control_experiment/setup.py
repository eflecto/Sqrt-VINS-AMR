from glob import glob
from setuptools import setup

name = "sirius_control_experiment"
setup(name=name, version="0.1.0", packages=[name], data_files=[
    ("share/ament_index/resource_index/packages", ["resource/" + name]),
    ("share/" + name, ["package.xml", "README.md"]),
    ("share/" + name + "/launch", glob("launch/*.launch.py")),
    ("share/" + name + "/routes", glob("routes/*.csv")),
], install_requires=["setuptools"], zip_safe=True,
   maintainer="eflecto", maintainer_email="119232979+eflecto@users.noreply.github.com",
   description="Simulation-first ground rover control", license="Proprietary",
   entry_points={"console_scripts": [
       n + " = " + name + ".nodes:" + n for n in
       ("sim_pose", "pose_adapter", "observer", "controller", "uart_preview")
   ] + ["offline_demo = " + name + ".offline:main"]})
