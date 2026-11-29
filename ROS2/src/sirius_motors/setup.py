from glob import glob
from setuptools import setup

name = 'sirius_motors'
setup(
    name=name, version='0.1.0', packages=[name],
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + name]),
        ('share/' + name, ['package.xml', 'README.md']),
        ('share/' + name + '/config', glob('config/*.yaml')),
        ('share/' + name + '/launch', glob('launch/*.launch.py')),
    ],
    install_requires=['setuptools'], tests_require=['pytest'], zip_safe=True,
    entry_points={'console_scripts': [
        'motor_uart_node = sirius_motors.motor_uart_node:main',
    ]},
)
