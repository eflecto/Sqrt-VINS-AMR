"""Collision events from the Gazebo lab only; model geometry never acts as an estimator."""
from pathlib import Path
import re
from xml.etree import ElementTree as ET
from .long_demo import shape

CONTACT_GZ="/sirius/diagnostic/contact/walls"
FLOOR_GZ="/sirius/diagnostic/contact/floor_probe"


def collision_pair(a,b):
    def split(n):
        return [s for s in re.split(r"::|/",n) if s]
    for r,o in ((split(a),split(b)),(split(b),split(a))):
        if not (len(r)>=3 and r[-3]=="sirius" and r[-1] in ("chassis","tyre")):
            continue
        if o and o[-1]=="floor" and "laboratory" in o:
            return "floor"
        if len(o)>=3 and o[-3].startswith("wall_district_") and o[-1]=="wall_mass":
            return "wall"
    return "other"


def sub(parent,tag,value):
    e=ET.SubElement(parent,tag)
    e.text=str(value)
    return e


def sensor(link,name,collision,topic):
    s=ET.SubElement(link,"sensor",{"name":name,"type":"contact"})
    sub(s,"always_on","true")
    sub(s,"topic",topic)
    contact=ET.SubElement(s,"contact")
    sub(contact,"collision",collision)
    sub(contact,"topic",topic)


def install(world_file,fixture=False):
    tree=ET.parse(world_file)
    world=tree.find("world")
    assert world.get("name")=="sirius_lab"
    ET.SubElement(world,"plugin",{"filename":"gz-sim-contact-system",
                                "name":"gz::sim::systems::Contact"})
    if fixture:
        w=ET.SubElement(world,"model",{"name":"wall_district_stop_fixture"})
        sub(w,"static","true")
        sub(w,"pose","9.50 .06 0 0 0 0")
        link=ET.SubElement(w,"link",{"name":"fixture"})
        shape(link,"visual","orange_smoke_wall",(0,0,.6,0,0,0),(.22,4.4,1.2),(.8,.32,.16))
        shape(link,"collision","wall_mass",(0,0,.6,0,0,0),(.22,4.4,1.2))
        shades=[(.82,.83,.74),(.15,.20,.25),(.24,.55,.35),(.18,.42,.64)]
        # Provide true geometric feature marks, including at camera height
        # when the front of the rover is about to touch the fixture.
        for i in range(14):
            for j in range(4):
                y=-1.95+.30*i+.031*((i+j)%3)
                z=.12+.27*j
                shade=shades[(i*7+j*3+i*j)%len(shades)]
                shape(link,"visual",f"fixture_tile_{i}_{j}",(-.112,y,z,0,0,0),(.006,.19,.16),shade)
        for i in range(14):
            for j in range(12):
                y=-.16+.026*i
                z=.11+.027*j
                shade=shades[(i*7+j*3+i*j)%len(shades)]
                shape(link,"visual",f"fixture_near_{i}_{j}",(-.116,y,z,0,0,0),(.005,.017,.017),shade)
        # One wheel is monitored only in the fixture smoke to exercise the ignore
        # path against real contacts. It is not included in the main DDS traffic.
        wheel=world.find("./model[@name='sirius']/link[@name='left_middle_wheel']")
        sensor(wheel,"floor_negative_control","tyre",FLOOR_GZ)
    count=0
    for block in world.findall("model"):
        if not block.get("name","").startswith("wall_district_"):continue
        for l in block.findall("link"):
            if l.find("collision[@name='wall_mass']") is not None:
                sensor(l,"physical_wall_sensor","wall_mass",CONTACT_GZ)
                count+=1
    if count<200: raise ValueError("Missing Gazebo corridor wall collision geometry")
    ET.indent(tree,space="  ")
    tree.write(world_file,encoding="utf-8",xml_declaration=True)
    Path(world_file).with_name("collision_profile.txt").write_text(
        f"Gazebo only. Wall sensors={count}. Floor smoke fixture={fixture}. Model and wall contact names required.\n")
