"""Targeted vhost group regression; run only in isolated CI."""
import re
import time
import unittest
from pathlib import Path
from test_tls import TLS, checked, run

class Groups(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        TLS.setUpClass()
        cls.addClassCleanup(TLS.doClassCleanups)
        cls.p = TLS.p
        cls.conf = Path("/etc/apache2/sites-enabled/000-wcp-test.conf")

    def configure(self, a="", b="", global_groups="", reverse=False):
        """Mermaid: flowchart TD; A[Stop server] --> B[Write vhosts] --> C[Validate] --> D[Start]."""
        run("apache2ctl", "stop")
        for _ in range(50):
            if run("pgrep", "-x", "apache2").returncode != 0:
                break
            time.sleep(.1)
        else:
            self.fail("Apache did not stop")
        def vhost(name, directory, directives):
            return f"""<VirtualHost *:443>
ServerName {name}
DocumentRoot "{self.p}/{directory}"
SSLEngine on
SSLCertificateFile "{self.p}/server.pem"
SSLCertificateKeyFile "{self.p}/server.key"
SSLVerifyClient none
{directives}
<Directory "{self.p}/{directory}">
Require all granted
</Directory>
</VirtualHost>
"""
        hosts = [vhost("default.test", "default", a),
                 vhost("wcp.test", "protected", b)]
        self.conf.write_text(global_groups+"\n"+"".join(hosts[::-1] if reverse else hosts))
        checked("apache2ctl", "configtest")
        checked("apache2ctl", "start")
        time.sleep(.3)

    def probe(self, group, host="wcp.test", sni=None, protocol="-tls1_3", extra=()):
        args = ["openssl", "s_client", "-connect", "127.0.0.1:443",
                "-CAfile", str(self.p/"ca.pem"), "-verify_return_error",
                "-verify_hostname", host, protocol, "-groups", group,
                "-brief", "-ign_eof"]
        args += ["-noservername"] if sni == "" else ["-servername", sni or host]
        return run(*args, *extra, input=f"GET /index.html HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\n\r\n")

    def accept(self, group, host="wcp.test", negotiated=None, **kw):
        r = self.probe(group, host, **kw)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("HTTP/1.1 200", r.stdout)
        self.assertIn("DEFAULT_TEST" if host=="default.test" else "WCP_PROTECTED_TEST", r.stdout)
        self.assertRegex(r.stderr, r"Peer Temp Key: "+re.escape(negotiated or group)+r"[,\s]")
        return r

    def reject(self, group, host="wcp.test", **kw):
        r = self.probe(group, host, **kw)
        self.assertNotIn("HTTP/1.1 200", r.stdout)
        self.assertNotIn("CONNECTION ESTABLISHED", r.stderr)
        self.assertRegex(r.stderr.lower(), r"alert handshake failure|alert illegal parameter")
        self.assertNotRegex(r.stderr.lower(), r"connection refused|verify failed|unknown option")

    def test_A01(self):
        self.configure("", "SSLOpenSSLConfCmd Groups X25519MLKEM768")
        self.accept("X25519MLKEM768")
    def test_A02(self):
        self.configure("", "SSLOpenSSLConfCmd Groups X25519MLKEM768")
        self.reject("X25519")
    def test_A03(self):
        self.configure("", "SSLOpenSSLConfCmd Groups X25519MLKEM768")
        self.accept("X25519", "default.test")
    def test_A04(self):
        self.configure("SSLOpenSSLConfCmd Groups X25519", "SSLOpenSSLConfCmd Groups P-256")
        self.accept("X25519", "default.test")
        self.accept("P-256", negotiated="prime256v1")
        self.reject("X25519")
    def test_A05(self):
        for reverse in (False, True):
            with self.subTest(reverse=reverse):
                self.configure("SSLOpenSSLConfCmd Groups X25519", "SSLOpenSSLConfCmd Groups P-256", reverse=reverse)
                self.accept("X25519", "default.test")
                self.reject("X25519")
    def test_A06(self):
        self.configure("", "SSLOpenSSLConfCmd Groups P-256")
        self.accept("X25519", "default.test")
        self.reject("X25519")
    def test_A07(self):
        self.configure("SSLOpenSSLConfCmd Groups P-256", "")
        self.accept("X25519")
    def test_A08(self):
        self.configure(global_groups="SSLOpenSSLConfCmd Groups X25519")
        self.accept("X25519")
        self.reject("P-256")
    def test_A09(self):
        self.configure("", "SSLOpenSSLConfCmd Groups P-256", "SSLOpenSSLConfCmd Groups X25519")
        self.reject("X25519")
        self.accept("P-256", negotiated="prime256v1")
    def test_A10(self):
        self.configure("", "SSLOpenSSLConfCmd Groups X25519\nSSLOpenSSLConfCmd Groups P-256")
        self.reject("X25519")
    def test_A11(self):
        self.configure("", "SSLOpenSSLConfCmd Curves P-256")
        self.reject("X25519")
    def test_A12(self):
        self.configure("", "SSLOpenSSLConfCmd Groups X25519\nSSLOpenSSLConfCmd Curves P-256")
        self.reject("X25519")
    def test_B01(self):
        self.configure("SSLOpenSSLConfCmd Groups X25519", "SSLOpenSSLConfCmd Groups P-256")
        self.accept("X25519", "default.test", sni="")
    def test_B02(self):
        self.configure("SSLOpenSSLConfCmd Groups X25519", "SSLOpenSSLConfCmd Groups P-256")
        self.accept("X25519", "default.test", sni="unknown.test")
    def test_B03(self):
        self.configure("", "ServerAlias alias.test\nSSLOpenSSLConfCmd Groups P-256")
        self.accept("P-256", sni="alias.test", negotiated="prime256v1")
        self.reject("X25519", sni="alias.test")
    def test_B04(self):
        self.configure("SSLOpenSSLConfCmd Groups X25519", "SSLOpenSSLConfCmd Groups P-256")
        r=self.probe("X25519", sni="default.test")
        # Observe HTTP routing separately from TLS policy; no new policy asserted.
        print("SNI/Host mismatch:", r.stdout, r.stderr)
        self.assertRegex(r.stderr, r"Peer Temp Key: X25519[,\s]")
    def test_B05(self):
        self.configure("", "SSLOpenSSLConfCmd Groups P-256")
        r=self.accept("X25519:P-256", negotiated="prime256v1", extra=("-msg",))
        self.assertGreaterEqual(len(re.findall(r"ServerHello", r.stdout+r.stderr)),2)
    def test_B06(self):
        self.configure("", "SSLOpenSSLConfCmd Groups P-256")
        self.reject("X25519")
    def test_B07(self):
        self.configure("", "SSLOpenSSLConfCmd Groups P-256")
        self.accept("P-256", negotiated="prime256v1", protocol="-tls1_2")
        self.reject("X25519", protocol="-tls1_2")
    def test_B08(self):
        self.configure("", "SSLOpenSSLConfCmd Groups P-256")
        self.accept("X25519:P-256", negotiated="prime256v1")

if __name__ == "__main__":
    unittest.main(verbosity=2)
