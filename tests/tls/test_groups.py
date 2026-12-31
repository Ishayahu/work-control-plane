"""Targeted vhost group regression; run only in isolated CI."""
import re
import time
import unittest
from pathlib import Path
import test_tls
from test_tls import checked, run
import os

class Groups(unittest.TestCase):
    prepare_pki = classmethod(test_tls.TLS.prepare_pki.__func__)
    @classmethod
    def setUpClass(cls):
        cls.prepare_pki()
        cls.conf = Path("/etc/apache2/sites-enabled/000-wcp-test.conf")
        cls.global_mode = os.environ.get("GROUPS_GLOBAL") == "1"
        cls.configs = {}
        configs = [
            ("", "SSLOpenSSLConfCmd Groups X25519MLKEM768", "", False),
            ("SSLOpenSSLConfCmd Groups X25519", "SSLOpenSSLConfCmd Groups P-256", "", False),
            ("SSLOpenSSLConfCmd Groups X25519", "SSLOpenSSLConfCmd Groups P-256", "", True),
            ("", "SSLOpenSSLConfCmd Groups P-256", "", False),
            ("SSLOpenSSLConfCmd Groups P-256", "", "", False),
            ("", "SSLOpenSSLConfCmd Groups X25519\nSSLOpenSSLConfCmd Groups P-256", "", False),
            ("", "SSLOpenSSLConfCmd Curves P-256", "", False),
            ("", "SSLOpenSSLConfCmd Groups X25519\nSSLOpenSSLConfCmd Curves P-256", "", False),
            ("", "ServerAlias alias.test\nSSLOpenSSLConfCmd Groups P-256", "", False),
        ]
        if cls.global_mode:
            g="SSLOpenSSLConfCmd Groups X25519"
            configs=[("", "", g, False), ("", "SSLOpenSSLConfCmd Groups P-256", g, False)]
        parts=[]
        for port, key in enumerate(configs, 8441):
            cls.configs[key]=port
            parts.append(cls.render(port, *key))
        cls.conf.write_text("LogLevel ssl:debug\n"+(g+"\n" if cls.global_mode else "")+"".join(parts))
        Path("/etc/apache2/ports.conf").write_text("".join(f"Listen {p}\n" for p in cls.configs.values()))
        checked("apache2ctl", "configtest")
        checked("apache2ctl", "start")
        cls.addClassCleanup(lambda: run("apache2ctl", "stop"))
        time.sleep(1)

    def configure(self, a="", b="", global_groups="", reverse=False):
        self.port=self.configs[(a,b,global_groups,reverse)]

    @classmethod
    def render(cls, port, a, b, global_groups, reverse):
        def vhost(name, directory, directives):
            return f"""<VirtualHost *:{port}>
ServerName {name}
DocumentRoot "{cls.p}/{directory}"
SSLEngine on
SSLCertificateFile "{cls.p}/server.pem"
SSLCertificateKeyFile "{cls.p}/server.key"
SSLVerifyClient none
{directives}
<Directory "{cls.p}/{directory}">
Require all granted
</Directory>
</VirtualHost>
"""
        hosts = [vhost("default.test", "default", a),
                 vhost("wcp.test", "protected", b)]
        return "".join(hosts[::-1] if reverse else hosts)

    def probe(self, group, host="wcp.test", sni=None, protocol="-tls1_3", extra=()):
        args = ["openssl", "s_client", "-connect", f"127.0.0.1:{self.port}",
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
        self.assertRegex(r.stderr, r"(?m)^(?:Peer Temp Key: (?:ECDH, )?|Negotiated TLS1\.3 group: )"+re.escape(negotiated or group)+r"(?:,|\s|$)")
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
        self.reject("X25519")
        self.accept("P-256", negotiated="prime256v1")
        print("XFAIL A07: verified unchanged default-group inheritance (outside patch scope)")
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
        self.assertIn("cf 21 ad 74 e5 9a 61 11 be 1d 8c 02 1e 65 b8 91", " ".join((r.stdout+r.stderr).lower().split()))
    def test_B06(self):
        self.configure("", "SSLOpenSSLConfCmd Groups P-256")
        self.reject("X25519")
    def test_B07(self):
        self.configure("", "SSLOpenSSLConfCmd Groups P-256")
        # TLS 1.2 supported_groups also constrains the ECDSA certificate curve.
        for group in ("P-256", "P-256:P-384", "X25519:P-384", "P-384"):
            r = self.probe(group, protocol="-tls1_2", extra=("-cipher", "ECDHE-ECDSA-AES256-GCM-SHA384", "-state"))
            print("B07 diagnostic", group, "exit", r.returncode, r.stderr, r.stdout, flush=True)
        self.accept("P-256", negotiated="prime256v1", protocol="-tls1_2", extra=("-cipher", "ECDHE-ECDSA-AES256-GCM-SHA384:ECDHE-RSA-AES256-GCM-SHA384"))
        self.reject("X25519", protocol="-tls1_2", extra=("-cipher", "ECDHE-ECDSA-AES256-GCM-SHA384:ECDHE-RSA-AES256-GCM-SHA384"))
    def test_B08(self):
        self.configure("", "SSLOpenSSLConfCmd Groups P-256")
        self.accept("X25519:P-256", negotiated="prime256v1")

if __name__ == "__main__":
    names = unittest.defaultTestLoader.getTestCaseNames(Groups)
    global_mode = os.environ.get("GROUPS_GLOBAL") == "1"
    names = [n for n in names if (n in ("test_A08", "test_A09")) == global_mode]
    result = unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite(Groups(n) for n in names))
    raise SystemExit(2 if result.errors or result.testsRun != len(names) else int(not result.wasSuccessful()))
