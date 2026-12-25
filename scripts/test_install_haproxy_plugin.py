import importlib.util
import subprocess
import unittest
from pathlib import Path


PATH = Path(__file__).with_name("install-haproxy-plugin.py")
SPEC = importlib.util.spec_from_file_location("install_haproxy_plugin", PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class HAProxyInstallationTest(unittest.TestCase):
    def test_guest_renders_and_validates_the_pinned_plugin_before_acceptance(self):
        script = MODULE.build_install_script("a" * 40)
        subprocess.run(["sh", "-n"], input=script, text=True, check=True)
        steps = [
            "pkg install -y haproxy32 py313-haproxy-cli",
            "make -C /usr/plugins/net/haproxy upgrade",
            "product_hash",
            "configctl template reload OPNsense/HAProxy",
            "test -s /usr/local/etc/haproxy.conf.staging",
            "/usr/local/opnsense/scripts/OPNsense/HAProxy/setup.sh",
            "/usr/local/sbin/haproxy -c -f /usr/local/etc/haproxy.conf.staging",
        ]
        positions = [script.index(step) for step in steps]
        self.assertEqual(positions, sorted(positions))
