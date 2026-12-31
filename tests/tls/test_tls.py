"""Real TLS integration tests, isolated container only."""
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[2]
HOST = "wcp.test"
MARKER = "WCP_PROTECTED_TEST"
GROUP = "X25519MLKEM768"
CIPHER = "TLS_AES_256_GCM_SHA384"

def run(*args, **kwargs):
    return subprocess.run(args, text=True, capture_output=True, timeout=20, **kwargs)

def checked(*args):
    r = run(*args)
    if r.returncode:
        raise RuntimeError(r.stderr)
    return r.stdout

class TLS(unittest.TestCase):
    @classmethod
    def prepare_pki(cls):
        """Mermaid: flowchart TD; A[Generate ephemeral PKI] --> B[Configure Apache] --> C[Start and verify positive control]."""
        if os.environ.get("WCP_TLS_ISOLATED_CI") != "1" or os.environ.get("GITHUB_ACTIONS") != "true":
            raise unittest.SkipTest("Requires isolated GitHub Actions container")
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.p = p = Path(tmp.name)
        p.chmod(0o755)
        print(checked("openssl", "version"), flush=True)
        for ca in ("ca", "foreign"):
            checked("openssl", "req", "-x509", "-newkey", "ec",
                    "-pkeyopt", "ec_paramgen_curve:secp384r1", "-nodes",
                    "-subj", "/CN="+ca, "-days", "2",
                    "-addext", "basicConstraints=critical,CA:TRUE,pathlen:0",
                    "-addext", "keyUsage=critical,keyCertSign,cRLSign",
                    "-keyout", str(p/(ca+".key")), "-out", str(p/(ca+".pem")))
        for name, ca, eku, days in (
            ("server", "ca", "serverAuth", "2"),
            ("client", "ca", "clientAuth", "2"),
            ("foreign-client", "foreign", "clientAuth", "2"),
            ("expired", "ca", "clientAuth", "0"),
            ("wrong-eku", "ca", "serverAuth", "2"),
        ):
            checked("openssl", "req", "-new", "-newkey", "ec",
                    "-pkeyopt", "ec_paramgen_curve:secp384r1", "-nodes",
                    "-subj", "/CN="+(HOST if name=="server" else name),
                    "-keyout", str(p/(name+".key")), "-out", str(p/(name+".csr")))
            ext = p/"ext"
            ext.write_text("basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\n"
                           +"extendedKeyUsage="+eku+"\n"
                           +("subjectAltName=DNS:wcp.test,DNS:default.test\n" if name=="server" else ""))
            checked("openssl", "x509", "-req", "-in", str(p/(name+".csr")),
                    "-CA", str(p/(ca+".pem")), "-CAkey", str(p/(ca+".key")),
                    "-CAcreateserial", "-days", days, "-extfile", str(ext),
                    "-out", str(p/(name+".pem")))
        for directory, marker in (("protected", MARKER), ("default", "DEFAULT_TEST")):
            d=p/directory
            d.mkdir(mode=0o755)
            (d/"index.html").write_text(marker)
    @classmethod
    def setUpClass(cls):
        cls.prepare_pki()
        p = cls.p
        Path(os.environ.get("WCP_TEST_VHOST_CONF", "/etc/apache2/sites-enabled/000-wcp-test.conf")).write_text(f"""<VirtualHost *:443>
ServerName default.test
DocumentRoot "{p}/default"
SSLEngine on
SSLCertificateFile "{p}/server.pem"
SSLCertificateKeyFile "{p}/server.key"
SSLVerifyClient none
<Directory "{p}/default">
Require all granted
</Directory>
</VirtualHost>
""" + (ROOT/"deploy/apache/wcp-tls.conf").read_text())
        os.environ.update(WCP_HOST=HOST,WCP_DOCROOT=str(p/"protected"),
                          WCP_SERVER_CERT=str(p/"server.pem"),WCP_SERVER_KEY=str(p/"server.key"),
                          WCP_CLIENT_CA=str(p/"ca.pem"))
        Path(os.environ.get("WCP_TEST_PORTS_CONF", "/etc/apache2/ports.conf")).write_text("Listen 443\n")
        checked("apache2ctl","configtest")
        checked("apache2ctl","start")
        cls.addClassCleanup(lambda: run("apache2ctl","stop"))
        time.sleep(2)
        r=cls.probe()
        if MARKER not in r.stdout or r.returncode:
            raise RuntimeError("Positive control failed: "+r.stdout+r.stderr)

    @classmethod
    def probe(cls, cert="client", group=GROUP, cipher=CIPHER,
              protocol="-tls1_3", sni=HOST, host=HOST, extra=(), port=443):
        """Mermaid: flowchart TD; A[Set TLS constraints] --> B[Verify server and connect] --> C[Send HTTP request] --> D[Capture result]."""
        args=["openssl","s_client","-connect",f"127.0.0.1:{port}",
              "-servername",sni,"-verify_hostname",sni,"-verify_return_error",
              "-CAfile",str(cls.p/"ca.pem"),protocol,"-groups",group,
              "-ciphersuites",cipher,"-brief","-ign_eof"]
        if cert:
            args+=["-cert",str(cls.p/(cert+".pem")),"-key",str(cls.p/(cert+".key"))]
        return run(*args,*extra,input=f"GET /index.html HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\n\r\n")

    def test_positive(self):
        r=self.probe()
        print(r.stderr)
        self.assertEqual(r.returncode,0)
        self.assertIn("HTTP/1.1 200",r.stdout)
        self.assertIn(MARKER,r.stdout)
        for expected in ("TLSv1.3",CIPHER,GROUP,"Verification: OK"):
            self.assertIn(expected,r.stderr)

    def test_negative_matrix(self):
        for label,kwargs in (
            ("classical",{"group":"X25519"}),
            ("tls12",{"protocol":"-tls1_2","group":"X25519"}),
            ("aes128",{"cipher":"TLS_AES_128_GCM_SHA256"}),
            ("no-cert",{"cert":None}),
            ("foreign-ca",{"cert":"foreign-client"}),
            ("expired",{"cert":"expired"}),
            ("wrong-eku",{"cert":"wrong-eku"}),
        ):
            with self.subTest(label=label):
                r=self.probe(**kwargs)
                print(label,r.stderr)
                self.assertNotIn(MARKER,r.stdout)
                self.assertNotIn("HTTP/1.1 200",r.stdout)
                self.assertRegex(r.stderr.lower(),r"alert|handshake failure")
                self.assertNotRegex(r.stderr.lower(),r"connection refused|unknown option|no such file|certificate verify failed")
                self.assertIn(MARKER,self.probe().stdout)

    def test_default_vhost_control(self):
        r=self.probe(cert=None,sni="default.test",host="default.test",group="X25519",port=443)
        self.assertIn("DEFAULT_TEST",r.stdout)
        self.assertNotIn(MARKER,r.stdout)

    def test_sni_host_mismatch(self):
        r=self.probe(cert=None,sni="default.test",host=HOST,group="X25519",port=443)
        self.assertNotIn(MARKER,r.stdout)
        self.assertNotIn(MARKER, self.probe(cert=None, sni="default.test", host=HOST).stdout)
        self.assertNotIn(MARKER, self.probe(cert=None, sni=HOST, host=HOST, port=443).stdout)

    def test_resumption_observation(self):
        session=self.p/"session.pem"
        first=self.probe(extra=("-sess_out",str(session)))
        self.assertIn(MARKER,first.stdout)
        if session.exists():
            second=self.probe(extra=("-sess_in",str(session)))
            print("Resumption attempt:",second.stderr,flush=True)
            self.assertIn(MARKER,second.stdout)
        else:
            print("No session exported",flush=True)

if __name__=="__main__":
    unittest.main(verbosity=2)
