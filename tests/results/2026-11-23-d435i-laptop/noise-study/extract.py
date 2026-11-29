import collections,struct,sys
from pathlib import Path
from rosbag2_py import SequentialReader,StorageOptions,ConverterOptions
from rclpy.serialization import deserialize_message
from sensor_msgs.msg import Image,Imu
reader=SequentialReader();reader.open(StorageOptions(uri=sys.argv[1],storage_id='mcap'),ConverterOptions('',''))
out=Path(sys.argv[2]).open('wb'); waiting=collections.deque();one={}; last=None;counts=collections.Counter()
while reader.has_next():
 topic,data,_=reader.read_next()
 if topic.endswith('/imu'):
  m=deserialize_message(data,Imu); t=m.header.stamp.sec+m.header.stamp.nanosec*1e-9;w=m.angular_velocity;a=m.linear_acceleration
  out.write(struct.pack('<c7d',b'I',t,w.x,w.y,w.z,a.x,a.y,a.z));counts['imu']+=1
  while waiting and waiting[0][0]<t:
   tc,left,right=waiting.popleft();out.write(struct.pack('<cd',b'C',tc));out.write(left);out.write(right);counts['pairs_fed']+=1
 elif topic.endswith('image_rect_raw'):
  m=deserialize_message(data,Image); s=m.header.stamp.sec*10**9+m.header.stamp.nanosec;t=m.header.stamp.sec+m.header.stamp.nanosec*1e-9
  if 'infra1/' in topic:k=0
  elif 'infra2/' in topic:k=1
  else:continue
  if last is not None and t<last+1/16:continue
  if (s,1-k) not in one:one[s,k]=m.data.tobytes();continue
  other=one.pop((s,1-k));this=m.data.tobytes()
  assert m.width==640 and m.height==480 and len(this)==640*480 and len(other)==640*480
  waiting.append((t,this if not k else other,other if not k else this));last=t
out.close();print(counts)

