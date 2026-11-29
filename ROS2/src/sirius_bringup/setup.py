from setuptools import setup

name = 'sirius_bringup'

setup(
    name=name,
    version='0.1.0',
    packages=[name],
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + name]),
        ('share/' + name, ['package.xml']),
        ('share/' + name + '/launch', ['launch/sensors.launch.py', 'launch/telemetry.launch.py']),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
)
