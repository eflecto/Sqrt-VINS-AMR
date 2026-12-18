"""Exercises the real CLI entrypoint against isolated nmcli/ip/fs fixtures."""
import configparser
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ID = "Sirius-Local"
UUID = "ce162c31-9a2d-46f2-a100-fd0cb1c07ca3"
PWD = "mock-French;WIFI=only-2026"
SOURCE = Path(__file__).with_name("sirius-hotspot.sh")


class Hotspot(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.fs = Path(self.tmp.name)
        self.bin = self.fs / "bin"
        self.bin.mkdir()
        self.config = self.fs / "Sirius-Local.nmconnection"
        self.active = self.fs / "active"
        self.active.write_text("aaaaaaaa-aaaa-4aaa-aaaa-aaaaaaaaaaaa:eth0\n")
        self.devices = self.fs / "wifi-state"
        self.devices.write_text("30 (disconnected)")
        self.routes = self.fs / "routes"
        self.routes.write_text(json.dumps([{"dst":"default","dev":"eth0"},{"dst":"192.168.1.0/24","dev":"eth0"}]))
        self.addr = self.fs / "address"
        self.addr.write_text('[{"addr_info":[{"local":"10.42.71.1","prefixlen":24}]}]')
        self.sys = self.fs / "sys4"
        for sub in ("conf/all", "conf/wlan0"):
            (self.sys / sub).mkdir(parents=True)
            (self.sys / sub / "forwarding").write_text("0\n")
        (self.sys / "ip_forward").write_text("0\n")
        self.log = self.fs / "calls"
        self.script = self.fs / "sirius-hotspot.sh"
        src = SOURCE.read_text()
        src = src.replace("PATH=/usr/sbin:/usr/bin:/sbin:/bin", f"PATH={self.bin}:/usr/sbin:/usr/bin:/sbin:/bin")
        src = src.replace("/etc/NetworkManager/system-connections/Sirius-Local.nmconnection", str(self.config))
        src = src.replace("/run/lock/sirius-hotspot.lock", str(self.fs / "lock"))
        src = src.replace("readonly SYS4='/proc/sys/net/ipv4'", f"readonly SYS4='{self.sys}'")
        # Test command logic in containers without root or a real VT, but keep
        # the SSH guard and profile safety checks. No production override exists.
        src = "\n".join(line for line in src.split("\n") if not any(
            marker in line for marker in ("(( EUID == 0 ))", "[[ -t 0", "$(tty) =~")
        )).replace("== 0:600", f"== {os.getuid()}:600")
        self.script.write_text(src)
        self.script.chmod(0o755)
        self.make_tool("nmcli", r'''import configparser,json,sys
from pathlib import Path
p=Path(__file__).resolve().parent.parent
up="ce162c31-9a2d-46f2-a100-fd0cb1c07ca3:wlan0\n"
a=sys.argv[1:]
with (p/"calls").open("a") as f: f.write(json.dumps(["nmcli"]+a)+"\n")
f=p/"Sirius-Local.nmconnection"
if a[-2:]==["show","--active"]: print((p/"active").read_text(),end="")
elif a[-2:]==["connection","show"]:
   if f.exists(): print("ce162c31-9a2d-46f2-a100-fd0cb1c07ca3:Sirius-Local")
elif "device" in a:
   name=a[a.index("-g")+1]
   print({"GENERAL.TYPE":"wifi","WIFI-PROPERTIES.AP":"yes","GENERAL.STATE":(p/"wifi-state").read_text()}[name])
elif "load" in a:
   if (p/"reject-load").exists(): sys.exit(1)
elif "up" in a:
   assert a[-4:] == ["uuid",up.split(":")[0],"ifname","wlan0"]
   if (p/"reject-up").exists(): sys.exit(1)
   with (p/"active").open("a") as f: f.write(up)
   if (p/"enable-forwarding-on-up").exists(): (p/"sys4/ip_forward").write_text("1\n")
elif "down" in a:
   assert a[-2:] == ["uuid",up.split(":")[0]]
   q=p/"active"; q.write_text(q.read_text().replace(up,""))
else:
   assert "show" in a and "uuid" in a, a
   cfg=configparser.ConfigParser(); cfg.read(f)
   key=a[a.index("-g")+1]
   if key=="connection.id": print(cfg["connection"]["id"])
   elif key=="connection.interface-name": print(cfg["connection"]["interface-name"])
   else: print("\n".join([ "no" if cfg["connection"]["autoconnect"]=="false" else "yes",
      cfg["wifi"]["mode"],cfg["wifi-security"]["key-mgmt"],cfg["ipv4"]["method"],
      cfg["ipv4"]["address1"],cfg["ipv4"].get("gateway",""),"yes",cfg["ipv6"]["method"] ]))
''')
        self.make_tool("ip", r'''import json,sys
from pathlib import Path
p=Path(__file__).resolve().parent.parent
a=sys.argv[1:]
assert a in [["-j","-4","route","show","table","all"],["-j","-4","addr","show","dev","wlan0"]], a
print((p/("routes" if "route" in a else "address")).read_text())
''')

    def make_tool(self, name, source):
        p = self.bin / name
        p.write_text("#!/usr/bin/python3\n" + source)
        p.chmod(0o755)

    def run_cli(self, *args, input=None, remoting=False):
        env = {name: value for name,value in os.environ.items() if not name.startswith("SSH_")}
        if remoting:
            env["SSH_CONNECTION"] = "192.0.2.1 49152 192.0.2.2 22"
        p = subprocess.run([self.script,*args], input=input, capture_output=True, text=True, env=env)
        self.assertNotIn(PWD,p.stdout+p.stderr)
        if self.log.exists():
            self.assertNotIn(PWD,self.log.read_text())
        return p

    def provision(self, *extra):
        p=self.run_cli("provision","wlan0", *extra, input=f"{PWD}\n{PWD}\n")
        self.assertEqual(p.returncode,0,p.stderr)
        return p

    def test_inactive_profile_protected_and_status(self):
        self.assertIn("not provisioned",self.run_cli("status").stdout)
        self.provision("Sirius-Rover")
        cfg=configparser.ConfigParser(); cfg.read(self.config)
        self.assertEqual(int(self.config.stat().st_mode) & 0o777,0o600)
        self.assertEqual(cfg["connection"]["autoconnect"],"false")
        self.assertEqual(cfg["ipv4"].get("gateway"),None)
        self.assertEqual(cfg["ipv4"]["method"],"manual")
        self.assertEqual(cfg["ipv4"]["address1"],"10.42.71.1/24")
        self.assertEqual(cfg["ipv6"]["method"],"disabled")
        self.assertEqual(cfg["wifi"]["ap-isolation"],"1")
        self.assertEqual(cfg["wifi-security"]["proto"],"rsn;")
        self.assertEqual(cfg["wifi-security"]["psk"],hashlib.pbkdf2_hmac("sha1",PWD.encode(),b"Sirius-Rover",4096,32).hex())
        self.assertNotIn(PWD,self.config.read_text())
        self.assertNotIn('"up"',self.log.read_text())
        self.assertIn("inactive",self.run_cli("status").stdout)
        self.assertNotIn(cfg["wifi-security"]["psk"],self.run_cli("status").stdout)

    def test_provision_refuses_overwrite_injection_bad_password(self):
        self.assertNotEqual(self.run_cli("provision","wlan0","nm\nssid=bad",input=f"{PWD}\n{PWD}\n").returncode,0)
        self.assertNotEqual(self.run_cli("provision","wlan0",input="bad\nbad\n").returncode,0)
        self.provision()
        old=self.config.read_bytes()
        self.assertNotEqual(self.run_cli("provision","wlan0",input=f"{PWD}\n{PWD}\n").returncode,0)
        self.assertEqual(self.config.read_bytes(),old)
        self.assertFalse(list(self.fs.glob(".sirius-ap.*")))

    def test_start_stop_only_own_profile_preserves_ethernet(self):
        self.provision()
        self.assertEqual(self.run_cli("start").returncode,0)
        self.assertIn("active on wlan0",self.run_cli("status").stdout)
        self.assertNotEqual(self.run_cli("start").returncode,0)
        self.assertEqual(self.run_cli("stop").returncode,0)
        self.assertEqual(self.run_cli("stop").returncode,0)
        self.assertEqual(self.active.read_text(),"aaaaaaaa-aaaa-4aaa-aaaa-aaaaaaaaaaaa:eth0\n")

    def test_refuses_active_wifi_or_ssh(self):
        self.provision()
        self.active.write_text(self.active.read_text()+"bbbbbbbb-bbbb-4bbb-bbbb-bbbbbbbbbbbb:wlan0\n")
        self.assertIn("active profile",self.run_cli("start").stderr)
        self.assertIn("SSH",self.run_cli("start",remoting=True).stderr)
        self.assertNotIn('"up"',self.log.read_text())

    def test_refuses_connecting_wifi_and_overlapping_subnet(self):
        self.provision()
        self.devices.write_text("40 (connecting)")
        self.assertIn("not disconnected",self.run_cli("start").stderr)
        self.devices.write_text("30 (disconnected)")
        self.routes.write_text('[{"dst":"10.42.0.0/16","dev":"wg0"}]')
        self.assertIn("overlaps",self.run_cli("start").stderr)
        self.assertNotIn('"up"',self.log.read_text())

    def test_refuses_forwarding_or_tampered_profile(self):
        self.provision()
        self.config.write_text(self.config.read_text().replace("method=manual","method=shared"))
        self.assertIn("configuration",self.run_cli("start").stderr)
        self.config.write_text(self.config.read_text().replace("method=shared","method=manual"))
        (self.sys / "conf/wlan0/forwarding").write_text("1\n")
        self.assertIn("forwarding",self.run_cli("start").stderr)
        self.assertNotIn('"up"',self.log.read_text())

    def test_rolls_back_own_profile_on_failed_wifi_up_or_binding(self):
        self.provision()
        flag=self.fs/"reject-up"; flag.touch()
        self.assertNotEqual(self.run_cli("start").returncode,0)
        flag.unlink()
        self.addr.write_text('[{"addr_info":[{"local":"10.42.71.99","prefixlen":24}]}]')
        self.assertIn("post-activation",self.run_cli("start").stderr)
        self.assertNotIn(UUID,self.active.read_text())
        self.assertIn("eth0",self.active.read_text())

    def test_postactivation_forwarding_fails_closed(self):
        self.provision()
        (self.fs / "enable-forwarding-on-up").touch()
        self.assertIn("post-activation",self.run_cli("start").stderr)
        self.assertNotIn(UUID,self.active.read_text())

    def test_actual_production_entrypoint_rejects_nonconsole(self):
        p=subprocess.run(["bash",str(SOURCE),"start"],text=True,capture_output=True,input="")
        self.assertNotEqual(p.returncode,0)
        self.assertRegex(p.stderr,"sudo|console")


if __name__ == "__main__":
    unittest.main(verbosity=2)
