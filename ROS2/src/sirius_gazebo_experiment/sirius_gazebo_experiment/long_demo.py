"""Deterministic S-course and Gazebo scenery without online textures."""
import csv
import math
from xml.etree import ElementTree as ET


def route_rows():
    span=9.
    k=2*math.pi/span
    amp=.57
    for i in range(31):
        u=i/30
        x=span*u
        phi=2*math.pi*u
        y=amp*(math.sin(phi)-.5*math.sin(2*phi))
        dy=amp*k*(math.cos(phi)-math.cos(2*phi))
        ddy=amp*k*k*(-math.sin(phi)+2*math.sin(2*phi))
        speed=.20+.27*math.sin(math.pi*u)**2
        yield x,y,ddy/(1+dy*dy)**1.5,speed


def write_course(filename):
    with filename.open("w",newline="",encoding="utf-8") as stream:
        table=csv.writer(stream)
        table.writerow(("x_m","y_m","curvature_1_m","v_m_s"))
        table.writerows(route_rows())


def shape(link,tag,name,pose,size,color=None):
    item=ET.SubElement(link,tag,{"name":name})
    ET.SubElement(item,"pose").text=" ".join(map(str,pose))
    geo=ET.SubElement(item,"geometry")
    ET.SubElement(ET.SubElement(geo,"box"),"size").text=" ".join(map(str,size))
    if color is not None:
        mat=ET.SubElement(item,"material")
        for field in ("ambient","diffuse"):
            ET.SubElement(mat,field).text=" ".join(map(str,(*color,1)))


def write_world(source,dest):
    tree=ET.parse(source)
    world=tree.find("world")
    link=world.find("./model[@name='laboratory']/link[@name='ground']")
    link.find("./visual[@name='wall']/pose").text="13 0 1.6 0 0 0"
    link.find("./visual[@name='wall']/geometry/box/size").text=".2 8 3.2"
    # Keep calibrated stereo untouched. Delete sparse, low foreground props.
    for v in list(link):
        if v.tag=="visual" and v.get("name","").startswith(("feature_","cap_")):
            link.remove(v)
    palette=[(.18,.5,.58),(.76,.52,.25),(.76,.80,.71),(.20,.28,.33),(.48,.61,.38),(.83,.29,.18)]
    for i in range(21):
        x=.65+.57*i
        for sign in (-1,1):
            key=f"s{str(sign).replace('-','m')}_{i}"
            y=sign*(1.8+(i%5)*.11)
            h=.26+.09*((i*13)%10)
            color=palette[(i*11+sign)%len(palette)]
            pose=(x,y,h/2,0,0,.08*(i%4))
            size=(.14+.03*(i%4),.20,h)
            shape(link,"visual","rack_"+key,pose,size,color)
            shape(link,"collision","rack_body_"+key,pose,size)
            for l in range(4):
                h2=(l+1)*h/5
                off=((i+l)%3-1)*.03
                shape(link,"visual",f"rack_face_{key}_{l}",(x-size[0]*.59,y+off,h2,0,0,pose[-1]),
                      (.026,.09,.049),palette[(i+l*2)%len(palette)])
            if i%3==0:
                shape(link,"visual","rail_"+key,(x+.48,sign*2.85,.19,0,0,.01),(.93,.14,.25),color)
    for i in range(215):
        x=.14+(i%32)*.38
        y=((i//32)-3)*.39
        shade=palette[(i*5+i//4)%len(palette)]
        shape(link,"visual",f"floor_pattern_{i}",(round(x,4),round(y,4),.003,0,0,.31*(i%7)),
              (.055+.016*(i%5),.034+.012*(i%4),.003),shade)
    for row in range(6):
        for col in range(16):
            k=col+16*row
            if (3*k+2*row)%7 in (0,2,4,6):
                shape(link,"visual",f"wall_tile_{k}",(12.887,-3.6+col*.46,.22+row*.45,0,0,0),
                      (.012,.31,.31),palette[(k+k//3)%len(palette)])
    ET.indent(tree,space="  ")
    tree.write(dest,encoding="utf-8",xml_declaration=True)
