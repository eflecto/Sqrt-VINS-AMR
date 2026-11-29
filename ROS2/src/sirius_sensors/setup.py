from setuptools import setup

name = 'sirius_sensors'

setup(
    name=name,
    version='0.1.0',
    packages=[name],
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + name]),
        ('share/' + name, ['package.xml']),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    entry_points={'console_scripts': [
        'gnss_node = sirius_sensors.gnss_node:main',
        'qmc5883l_node = sirius_sensors.qmc5883l_node:main',
    ]},
)
