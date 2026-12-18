from setuptools import setup
from glob import glob
name="sirius_gazebo_experiment"
setup(name=name,version="0.1.0",packages=[name],
      data_files=[("share/ament_index/resource_index/packages",["resource/"+name]),
                  ("share/"+name,["package.xml","README.md"]),
                  ("share/"+name+"/launch",glob("launch/*.launch.py")),
                  ("share/"+name+"/worlds",glob("worlds/*.sdf")),
                  ("share/"+name+"/config",glob("config/*.csv")),
                  ("share/"+name+"/config/vio",glob("config/vio/*.yaml"))],
      install_requires=["setuptools"],license="Proprietary",
      entry_points={"console_scripts":[n+" = "+name+".nodes:"+n for n in
          ("filter_imu","observer","controller","gazebo_drive","record_run","stereo_fault_gate")]+["survey_aid = "+name+".survey_ros:main"]})
