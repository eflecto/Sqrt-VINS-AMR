"""Continuous stadium course for the endurance experiment. No truth interface."""
import math
from xml.etree import ElementTree as ET
from sirius_control_experiment.model import wheel_law
from .long_demo import shape


def clamp(x,a,b):
    return max(a,min(b,x))


def wrap(a):
    return math.atan2(math.sin(a),math.cos(a))


class LoopRoute:
    def __init__(self,params,radius=2.50,straight=12.,cruise=.78,corner=.62):
        if not (2. <= radius <=6. and 5.<=straight<=15. and .20<=corner<=cruise<=.8):
            raise ValueError("unsupported test stadium")
        self.r,self.l,self.cruise,self.corner=radius,straight,cruise,corner
        self.perimeter=2*straight+2*math.pi*radius
        self.p=params
        self.last=None
        self.progress=0.

    def nearest(self,x,y):
        r,l=self.r,self.l
        x0=clamp(x,0.,l)
        candidates=[(x0,0.,0.,0.,x0),(x0,2*r,math.pi,0.,l+math.pi*r+(l-x0))]
        q=math.atan2(y-r,x-l)
        right=clamp(q,-math.pi/2,math.pi/2) if x>=l else (math.pi/2 if y>r else -math.pi/2)
        q=math.atan2(y-r,x)%(2*math.pi)
        left=clamp(q,math.pi/2,3*math.pi/2) if x<=0 else (math.pi/2 if y>r else 3*math.pi/2)
        for xc,angle,offset in [(l,right,l),(0.,left,2*l+math.pi*r)]:
            origin=-math.pi/2 if xc else math.pi/2
            candidates.append((xc+r*math.cos(angle),r+r*math.sin(angle),
                angle+math.pi/2,1/r,offset+(angle-origin)*r))
        a,b,h,k,s=min(candidates,key=lambda v:(v[0]-x)**2+(v[1]-y)**2)
        return s,h,k,math.hypot(x-a,y-b),math.cos(h)*(y-b)-math.sin(h)*(x-a)

    def speed_at(self,s):
        s=s%self.perimeter
        l,r=self.l,self.r
        u=s if s<=l else s-l-math.pi*r
        if not 0 <= u <= l:
            return self.corner
        d=clamp(min(u,l-u)/1.30,0.,1.)
        return self.corner+(self.cruise-self.corner)*d*d*(3.-2.*d)

    def command(self,pose,slip=(0.,0.,0.)):
        x,y,yaw=pose
        s,h,k,_,signed=self.nearest(x,y)
        if self.last is not None:
            ds=(s-self.last+self.perimeter/2)%self.perimeter-self.perimeter/2
            self.progress+=ds
        self.last=s
        v=min(self.speed_at(s),.24+.55*clamp(self.progress/1.75,0.,1.))
        return wheel_law(wrap(h-yaw),signed,k,v,slip,p=self.p)


def write_world(base,dest):
    tree=ET.parse(base)
    scene=tree.find("world/model[@name='laboratory']/link")
    for visual in list(scene):
        if visual.tag=="visual" and visual.get("name","")!="floor":
            scene.remove(visual)
    for geo in scene.findall("./*/geometry/box/size"):
        geo.text="40 24 .08"
    palette=[(.30,.48,.53),(.72,.55,.29),(.75,.78,.72),(.18,.21,.29),(.45,.56,.35),(.79,.32,.22)]
    # Islands, posts and irregular texture have explicit clearance from the stadium.
    for k in range(25):
        x=-.65+k*.56
        for j,y in enumerate((-1.18,1.15,3.85,6.18)):
            h=.18+.11*((k*13+j*5)%8)
            c=palette[(k*7+j*3)%len(palette)]
            a=.08*((k+2*j)%4)
            sx=.12+.041*((k+j)%4)
            shape(scene,"visual",f"column_{j}_{k}",(x,y,h/2,0,0,a),(sx,.20,h),c)
            shape(scene,"collision",f"column_c_{j}_{k}",(x,y,h/2,0,0,a),(sx,.20,h))
            for strip in range(3):
                shade=palette[(k+strip*2+j+1)%len(palette)]
                shape(scene,"visual",f"v_{j}_{k}_{strip}",(x-sx*.52,y+(strip-1)*.034,h*(strip+1)/4,0,0,a),
                    (.02,.080,.047),shade)
    for side in (-1,1):
        for i in range(8):
            a=-1.42+2.84*i/7
            x=(12. if side>0 else 0.)+side*3.57*math.cos(a)
            y=2.5+3.57*math.sin(a)
            color=palette[(i*3+side)%len(palette)]
            h=.23+.087*((i*7)%8)
            shape(scene,"visual",f"arc_{side}_{i}",(x,y,h/2,0,0,a),(.21,.31,h),color)
            shape(scene,"collision",f"arc_c_{side}_{i}",(x,y,h/2,0,0,a),(.21,.31,h))
    # An asymmetric synthetic floor pattern, not detected points drawn over images.
    for i in range(336):
        u=(i%32)*.52-2.
        v=(i//32)*.69-1.38
        c=palette[(i*131+i//3)%len(palette)]
        shape(scene,"visual",f"tile_{i}",(u+.07*math.sin(i*13),v+.06*math.cos(i*7),.002,0,0,.46*(i%5)),
              (.075+.021*(i%5),.054+.020*(i%6),.003),c)
    ET.indent(tree,space="  ")
    tree.write(dest,encoding="utf-8",xml_declaration=True)
