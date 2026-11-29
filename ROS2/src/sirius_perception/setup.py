from setuptools import setup

name = 'sirius_perception'

setup(
    name=name,
    version='0.1.0',
    packages=[name],
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + name]),
        ('share/' + name, ['package.xml']),
    ],
    install_requires=['setuptools'],
    entry_points={'console_scripts': [
        'person_tracker_node = sirius_perception.person_tracker_node:main',
    ]},
)
