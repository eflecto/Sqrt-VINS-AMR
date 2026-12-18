"""15x corridor network: analytic route, physical walls and baked mesh markers."""
from dataclasses import dataclass
import csv
import json
import math
import struct
import zlib
import random
from xml.etree import ElementTree as ET

from sirius_control_experiment.model import wheel_law
from .long_demo import shape

X_MIN,X_MAX,Y_MIN,Y_MAX=-15.,171.,-7.5,106.5
EAST=156.
X=[-9.,*map(float,range(0,int(EAST)+1,12))]
Y=[float(i*9) for i in range(12)]
CROSS_WIDTH=4.6
CORNER_R=3.
CRUISE=.90
TURN=.63
PALETTE=[(.18,.50,.58),(.76,.52,.25),(.76,.80,.71),(.20,.28,.33),(.48,.61,.38),(.83,.29,.18),
         (.43,.49,.55),(.36,.39,.44),(.57,.46,.40),(.43,.57,.57),(.30,.34,.39),(.15,.19,.25)]
REGION=["Entry","Mechanical","Panels","Warehouse","Assembly","Archive","Materials","Maintenance","Dock"]


def clamp(x,a,b):
    return max(a,min(b,x))


def wrap(a):
    return math.atan2(math.sin(a),math.cos(a))


def sector(x,y):
    i=int(clamp(math.floor((x-X_MIN)/((X_MAX-X_MIN)/3)),0,2))
    j=int(clamp(math.floor((y-Y_MIN)/((Y_MAX-Y_MIN)/3)),0,2))
    return REGION[3*j+i]


def vertices():
    route=[(0.,0.),(EAST,0.)]
    for j,y in enumerate(Y[1:],start=1):
        left=j%2
        route+=[(EAST if left else 0.,y),(-9. if j==len(Y)-1 else 0. if left else EAST,y)]
    route+=[(-9.,0.)]
    return route


@dataclass(frozen=True)
class Piece:
    s: float
    start: tuple
    heading: float
    length: float
    k: float=0.

    def xyh(self,t):
        h=self.heading
        x,y=self.start
        k=self.k
        if not k:return x+t*math.cos(h),y+t*math.sin(h),h
        return x+(math.sin(h+k*t)-math.sin(h))/k,y+(math.cos(h)-math.cos(h+k*t))/k,h+k*t

    def nearest(self,x,y):
        ox,oy=self.start
        c,s0=math.cos(self.heading),math.sin(self.heading)
        if not self.k:
            return clamp((x-ox)*c+(y-oy)*s0,0,self.length)
        cx,cy=ox-s0/self.k,oy+c/self.k
        a=math.atan2((x-cx)*self.k,-(y-cy)*self.k)
        d=wrap(a-self.heading)/self.k
        if 0<=d<=self.length:return d
        bx,by,_=self.xyh(self.length)
        return self.length if (x-bx)**2+(y-by)**2<(x-ox)**2+(y-oy)**2 else 0.


def route_pieces():
    v=vertices()
    starts=[]
    ends=[]
    angles=[]
    signs=[]
    for i,(x,y) in enumerate(v):
        a,b=v[i-1];c,d=v[(i+1)%len(v)]
        ah,bh=math.atan2(y-b,x-a),math.atan2(d-y,c-x)
        turn=wrap(bh-ah)
        r=CORNER_R*math.tan(abs(turn)/2)
        starts.append((x-r*math.cos(ah),y-r*math.sin(ah)))
        ends.append((x+r*math.cos(bh),y+r*math.sin(bh)))
        angles.append(ah)
        signs.append(turn)
    # Begin on the known (0,0), heading +X before the first corridor.
    out=[]
    s=0.
    for i,origin in enumerate(ends):
        j=(i+1)%len(v)
        length=math.dist(origin,starts[j])
        a=math.atan2(starts[j][1]-origin[1],starts[j][0]-origin[0])
        out.append(Piece(s,origin,a,length))
        s+=length
        if abs(signs[j])>1e-9:
            length=abs(signs[j])*CORNER_R
            out.append(Piece(s,starts[j],angles[j],length,math.copysign(1/CORNER_R,signs[j])))
            s+=length
    return out


class CorridorRoute:
    def __init__(self,params):
        from scipy.spatial import cKDTree
        self.p=params
        self.last=None
        self.progress=0.
        self.pieces=route_pieces()
        self.perimeter=self.pieces[-1].s+self.pieces[-1].length
        cloud=[]
        self.owners=[]
        for i,p in enumerate(self.pieces):
            n=max(1,math.ceil(p.length/.9))
            for j in range(n+1):
                cloud.append(p.xyh(j*p.length/n)[:2])
                self.owners.append(i)
        self.search=cKDTree(cloud)

    def nearest(self,x,y):
        _,ii=self.search.query((x,y),k=6)
        candidates=set(self.owners[j] for j in ii)
        out=[]
        for i in candidates:
            p=self.pieces[i]
            t=p.nearest(x,y)
            a,b,h=p.xyh(t)
            out.append((p.s+t,h,p.k,math.hypot(x-a,y-b),math.cos(h)*(y-b)-math.sin(h)*(x-a)))
        return min(out,key=lambda r:r[3])

    def speed_at(self,s):
        s%=self.perimeter
        for i,p in enumerate(self.pieces):
            if s<=p.s+p.length:
                if p.k:return TURN
                before=abs(self.pieces[i-1].k)>0
                after=(i+1<len(self.pieces) and abs(self.pieces[i+1].k)>0)
                d0=s-p.s if before else 4.
                d1=p.length-(s-p.s) if after else 4.
                u=clamp(min(d0,d1)/3.7,0,1)
                return TURN+(CRUISE-TURN)*u*u*(3.-2*u)
        return TURN

    def command(self,pose,slip=(0.,0.,0.)):
        x,y,yaw=pose
        s,h,k,_,signed=self.nearest(x,y)
        if self.last is not None:
            self.progress+=(s-self.last+self.perimeter/2)%self.perimeter-self.perimeter/2
        self.last=s
        v=min(self.speed_at(s),.24+.66*clamp(self.progress/2.8,0.,1.))
        return wheel_law(wrap(h-yaw),signed,k,v,slip,p=self.p)


class Mesh:
    """One compact cullable mesh per scenery block. No camera overlays."""
    def __init__(self,x,y):
        self.x,self.y=x,y
        self.pos=[]
        self.faces={}
    
    def box(self,x,y,z,sx,sy,sz,col,angle=0.,flat=False):
        n=len(self.pos)+1
        c,s=math.cos(angle),math.sin(angle)
        for a,b,h in ((-1,-1,-1),(1,-1,-1),(1,1,-1),(-1,1,-1),
                      (-1,-1,1),(1,-1,1),(1,1,1),(-1,1,1)):
            dx,dy=a*sx/2,b*sy/2
            self.pos.append((x-self.x+dx*c-dy*s,y-self.y+dx*s+dy*c,z+h*sz/2))
        group=self.faces.setdefault(col,[])
        faces=((4,5,6,7),) if flat else ((4,5,6,7),(3,2,1,0),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7))
        group.extend(tuple(n+i for i in face) for face in faces)

    def save(self,p):
        # One material and one draw-group. UVs sample centred palette bands;
        # real flat normals let Ogre light the surfaces without white artifacts.
        lines=["mtllib palette.mtl","o corridor_batch"]
        lines+=["v %.5f %.5f %.5f"%xyz for xyz in self.pos]
        lines+=["vt %.7f .5"%((i+.5)/len(PALETTE)) for i in range(len(PALETTE))]
        normals=[]; faces=[]
        for col,group in sorted(self.faces.items()):
            for q in group:
                a,b,c=(self.pos[i-1] for i in q[:3])
                u,v=([y-x for x,y in zip(a,other)] for other in (b,c))
                normal=(u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0])
                norm=math.sqrt(sum(n*n for n in normal))
                normals.append("vn %.6f %.6f %.6f"%tuple(n/norm for n in normal))
                j=len(normals)
                faces.append("f "+" ".join(f"{i}/{col+1}/{j}" for i in q))
        lines+=normals+["usemtl corridor_texture"]+faces
        p.write_text("\n".join(lines)+"\n",encoding="ascii")


def write_palette(path):
    # 16 pixels to each shade to keep mipmap bleed away from the sampled centres.
    band=b"".join(bytes(int(round(v*255)) for v in color)*16 for color in PALETTE)
    def chunk(kind,data):
        return struct.pack(">I",len(data))+kind+data+struct.pack(">I",zlib.crc32(kind+data))
    header=struct.pack(">IIBBBBB",16*len(PALETTE),16,8,2,0,0,0)
    path.write_bytes(b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",header)+
                     chunk(b"IDAT",zlib.compress((b"\x00"+band)*16))+chunk(b"IEND",b""))


def set_val(parent,key,val):
    return setattr(ET.SubElement(parent,key),"text",val)


def place_mesh(parent,folder,name,m):
    model=ET.SubElement(parent,"model",{"name":name})
    set_val(model,"static","true")
    set_val(model,"pose",f"{m.x} {m.y} 0 0 0 0")
    ref=ET.SubElement(model,"link",{"name":"geometry"})
    v=ET.SubElement(ref,"visual",{"name":"batched_markers"})
    set_val(v,"cast_shadows","false")
    p=folder/(name+".obj")
    m.save(p)
    set_val(ET.SubElement(ET.SubElement(v,"geometry"),"mesh"),"uri",p.resolve().as_uri())
    material=ET.SubElement(v,"material")
    set_val(material,"ambient",".86 .86 .86 1")
    set_val(material,"diffuse","1 1 1 1")
    set_val(material,"specular",".02 .02 .02 1")
    metal=ET.SubElement(ET.SubElement(material,"pbr"),"metal")
    set_val(metal,"albedo_map",(folder/"palette.png").resolve().as_uri())
    set_val(metal,"roughness","0.85")
    set_val(metal,"metalness","0")
    return ref


def panels(m,rng,facade,x1,x2,yy,z_limit,col,vertical=False):
    # Same coloured square panels as the lab, unique asymmetric arrangement
    # plus low rails and raised trim to make real tracked image corners.
    for j in range(4):
        for i in range(max(1,int((x2-x1)/.61))):
            cx=x1+.28+(i+.12*rng.random())*.61
            if cx>x2-.18 or rng.random()>.62:continue
            z=.32+.43*j
            if z>z_limit-.15:continue
            c=rng.choice([0,1,2,3,4,5,col,6])
            w=.18+.21*rng.random()
            hh=.18+.13*rng.random()
            if vertical:m.box(yy,cx,z,.055,w,hh,c)
            else:m.box(cx,yy,z,w,.055,hh,c)
    # Contrast band with discontinuities, physically in front of the wall.
    for i in range(3):
        cx=x1+(i+.5)*(x2-x1)/3
        if vertical:m.box(yy,cx,.122,.080,.64,.15,(facade+i)%6)
        else:m.box(cx,yy,.122,.64,.080,.15,(facade+i)%6)


def write_world(base,dest):
    scene_dir=dest.parent/"corridor_meshes"
    scene_dir.mkdir()
    write_palette(scene_dir/"palette.png")
    (scene_dir/"palette.mtl").write_text("newmtl corridor_texture\nKa .8 .8 .8\nKd 1 1 1\nKs .02 .02 .02\nNs 10\nillum 2\nmap_Kd palette.png\n",encoding="ascii")
    tree=ET.parse(base)
    world=tree.find("world")
    link=world.find("./model[@name='laboratory']/link")
    for item in list(link):
        if item.tag=="visual" and item.get("name")!="floor":
            link.remove(item)
    bx=(X_MIN+X_MAX)/2
    by=(Y_MIN+Y_MAX)/2
    for item in link:
        if item.get("name")=="floor":
            z="-.04" if item.tag=="collision" else "-.041"
            item.find("pose").text=f"{bx} {by} {z} 0 0 0"
            item.find("geometry/box/size").text=f"{X_MAX-X_MIN} {Y_MAX-Y_MIN} .08"
    blocks=0
    wall_records=[]
    half=CROSS_WIDTH/2
    xs=[X_MIN,*X,X_MAX]
    ys=[Y_MIN,*Y,Y_MAX]
    for i,(a,b) in enumerate(zip(xs,xs[1:])):
        for j,(c,d) in enumerate(zip(ys,ys[1:])):
            l,r=a+(half if i else 0),b-(half if i<len(xs)-2 else 0)
            bot,top=c+(half if j else 0),d-(half if j<len(ys)-2 else 0)
            if r-l<.75 or top-bot<.75:continue
            x,y=(l+r)/2,(bot+top)/2
            rng=random.Random(46941+1009*i+593*j)
            m=Mesh(x,y)
            h=1.78+.47*rng.random()
            shade=6+(i*11+j*7)%5
            m.box(x,y,h/2,r-l,top-bot,h,shade)
            m.box(x,y,h+.039,r-l+.012,top-bot+.012,.072,11)
            panels(m,rng,0,l,r,bot-.023,h,shade)
            panels(m,rng,3,l,r,top+.023,h,shade)
            panels(m,rng,2,bot,top,l-.023,h,shade,vertical=True)
            panels(m,rng,5,bot,top,r+.023,h,shade,vertical=True)
            model=place_mesh(world,scene_dir,f"wall_district_{i:02d}_{j:02d}",m)
            shape(model,"collision","wall_mass",(0,0,h/2,0,0,0),(r-l,top-bot,h))
            blocks+=1
            wall_records.append([l,bot,r,top])
    # Ground markers and genuinely raised, but low (<4mm) visual floor seams.
    tile=18.
    for i in range(math.ceil((X_MAX-X_MIN)/tile)):
        for j in range(math.ceil((Y_MAX-Y_MIN)/tile)):
            x=X_MIN+i*tile
            y=Y_MIN+j*tile
            rng=random.Random(3017*i+113*j+79)
            m=Mesh(x+tile/2,y+tile/2)
            for p in range(210):
                a,b=x+rng.random()*tile,y+rng.random()*tile
                if a>X_MAX or b>Y_MAX or a<X_MIN or b<Y_MIN:continue
                if min(abs(a-z) for z in X)>half and min(abs(b-z) for z in Y)>half:continue
                m.box(a,b,.002,.075+.22*rng.random(),.045+.17*rng.random(),.003,rng.choice((0,1,2,6,7,10,11)),
                      angle=rng.uniform(-3.14,3.14),flat=True)
            if m.pos:place_mesh(world,scene_dir,f"floor_features_{i:02d}_{j:02d}",m)
    # Warm/cool real Gazebo lamps at selected intersections; not drawn over the video.
    for i,(x,y) in enumerate(((25.,0.),(62.,0.),(101.,9.),(35.,27.),(84.,36.),(107.,54.),(38.,63.),(72.,81.))):
        lamp=ET.SubElement(world,"light",{"type":"point","name":"zone_light_%s"%i})
        set_val(lamp,"pose",f"{x} {y} 4.3 0 0 0")
        set_val(lamp,"diffuse",(".67 .56 .41 1" if i%2==0 else ".39 .61 .75 1"))
        set_val(lamp,"specular",".08 .08 .08 1")
        set_val(lamp,"cast_shadows","false")
        atten=ET.SubElement(lamp,"attenuation")
        set_val(atten,"range","9")
        set_val(atten,"constant","0.65")
        set_val(atten,"linear","0.12")
        set_val(atten,"quadratic","0.035")
    ET.indent(tree,space="  ")
    tree.write(dest,encoding="utf-8",xml_declaration=True)
    rs=route_pieces()
    route_len=rs[-1].s+rs[-1].length
    with (dest.parent/"corridor_plan.csv").open("w",newline="",encoding="utf-8") as f:
        w=csv.writer(f);w.writerow(("s_m","x_m","y_m","yaw_rad","sector"))
        for p in rs:
            count=max(1,math.ceil(p.length/.5))
            for i in range(count):
                t=p.length*i/count
                x,y,h=p.xyh(t)
                w.writerow((p.s+t,x,y,h,sector(x,y)))
        w.writerow((route_len,0.,0.,0.,sector(0.,0.)))
    (dest.parent/"corridor_map.json").write_text(json.dumps(dict(
      floor_m2=(X_MAX-X_MIN)*(Y_MAX-Y_MIN),baseline_stadium_floor_m2=40*24,
      usable_corridor_area_m2=(X_MAX-X_MIN)*(Y_MAX-Y_MIN)-sum((r-l)*(t-b) for l,b,r,t in wall_records),
      wall_blocks=blocks,
      bounds=[X_MIN,Y_MIN,X_MAX,Y_MAX],wall_rectangles=wall_records,nominal_width_m=CROSS_WIDTH,
      closed_path_m=route_len,sectors=REGION,cruise_m_s=CRUISE,turn_m_s=TURN,
      maximum_wheel_rad_s=12),indent=2)+"\n")
