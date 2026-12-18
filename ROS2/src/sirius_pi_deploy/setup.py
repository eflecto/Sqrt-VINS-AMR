from setuptools import setup
from glob import glob

PACKAGE='sirius_pi_deploy'
setup(name=PACKAGE, version='0.1.0', packages=[PACKAGE],
      package_data={PACKAGE:['static/index.html','static/app.js','static/style.css']},
      data_files=[
          ('share/ament_index/resource_index/packages',['resource/'+PACKAGE]),
          ('share/'+PACKAGE,['package.xml','README.md']),
          ('share/'+PACKAGE+'/launch',glob('launch/*.launch.py')),
      ],
      install_requires=['setuptools'],zip_safe=False,
      entry_points={'console_scripts':['pilot = sirius_pi_deploy.servo:main']})
