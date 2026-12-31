"""Additional isolated real-HTTP/TLS regression scenarios C–F."""
import concurrent.futures
import os
from pathlib import Path
import re
import time
import unittest
from test_tls import TLS, checked, run

class Extended(unittest.TestCase):
    prepare_pki = classmethod(TLS.prepare_pki.__func__)

    @classmethod
    def setUpClass(cls):
        cls.prepare_pki()
        p=cls.p
        # Generate a CRL containing a real client certificate.
        (p/"index").write_text("")
        (p/"serial").write_text("1000\n")
        (p/"crlnumber").write_text("1000\n")
        ca=p/"ca.cnf"
        ca.write_text(f"""[ca]
default_ca=local
[local]
database={p}/index
new_certs_dir={p}
certificate={p}/ca.pem
private_key={p}/ca.key
serial={p}/serial
crlnumber={p}/crlnumber
default_md=sha384
default_crl_days=2
policy=policy
[policy]
commonName=supplied
""")
        checked("openssl","ca","-config",str(ca),"-revoke",str(p/"client.pem"),"-batch")
        checked("openssl","ca","-config",str(ca),"-gencrl","-out",str(p/"crl.pem"),"-batch")
        # CGI echoes the POST body and selected SSL variables.
        script=p/"protected"/"echo.cgi"
        script.write_text("#!/usr/bin/python3\nimport os,sys\nprint('Content-Type: text/plain\\n')\nprint('TLS='+os.environ.get('SSL_PROTOCOL',''))\nprint('VERIFY='+os.environ.get('SSL_CLIENT_VERIFY',''))\nprint('CN='+os.environ.get('SSL_CLIENT_S_DN_CN',''))\nprint(sys.stdin.read(int(os.environ.get('CONTENT_LENGTH') or 0)))\n")
        script.chmod(0o755)
        cls.conf=Path("/etc/apache2/sites-enabled/000-wcp-test.conf")
        cls.ports=Path("/etc/apache2/ports.conf")
        # C and D use distinct default/target policies on a shared port.
        # E uses the same topology, with per-location authentication and proxy.
        def host(port,name,root,extra):
            return f"""<VirtualHost *:{port}>
ServerName {name}
DocumentRoot "{p}/{root}"
SSLEngine on
SSLCertificateFile "{p}/server.pem"
SSLCertificateKeyFile "{p}/server.key"
SSLCACertificateFile "{p}/ca.pem"
SSLVerifyClient none
SSLVerifyDepth 1
<Directory "{p}/{root}">
Require all granted
Options +ExecCGI
AddHandler cgi-script .cgi
SSLOptions +StdEnvVars
</Directory>
{extra}
</VirtualHost>
"""
        default="SSLOpenSSLConfCmd Groups X25519:P-256:P-384"
        target="SSLOpenSSLConfCmd Groups P-256"
        auth="SSLVerifyClient require"
        # Backend client identity bundle includes private key; fixture only.
        bundle=p/"proxy-client.pem"
        bundle.write_bytes((p/"client.pem").read_bytes()+(p/"client.key").read_bytes())
        bundle.chmod(0o600)
        pairs={
          8461:(default,target+"\n"+auth),
          8462:(default,target+"\n"+auth+f'\nSSLCARevocationFile "{p}/crl.pem"\nSSLCARevocationCheck leaf'),
          8463:(default+"\n"+auth,target+"\n"+auth+f'\nSSLCACertificateFile "{p}/foreign.pem"'),
          8464:("SSLOpenSSLConfCmd Groups X25519",target+"\nSSLSessionTickets on"),
          8465:(default,target+"\n"+auth),
          8466:(default,target+f"""
<Location /echo.cgi>
SSLVerifyClient require
SSLVerifyDepth 1
</Location>
"""),
          8467:(default,target+f"""
SSLProxyEngine on
SSLProxyVerify require
SSLProxyCheckPeerName off
SSLProxyCheckPeerCN off
SSLProxyCACertificateFile "{p}/ca.pem"
SSLProxyMachineCertificateFile "{bundle}"
ProxyPass /public/ https://127.0.0.1:8468/
ProxyPass /private/ https://127.0.0.1:8469/
"""),
        }
        conf='SSLSessionCache shmcb:/tmp/wcp-extended-cache(512000)\n'
        for port,(a,b) in pairs.items():
            conf+=host(port,"default.test","default",a)+host(port,"wcp.test","protected",b)
        conf+=host(8468,"default.test","default","")+host(8469,"wcp.test","protected",auth)
        cls.ports.write_text("".join(f"Listen {port}\n" for port in [*pairs,8468,8469]))
        cls.conf.write_text(conf)
        checked("apache2ctl","configtest")
        from matrix_server import start
        start(cls, [*pairs,8468,8469])

    def probe(self,port=8461,cert="client",host="wcp.test",group="P-256:P-384",
              protocol="-tls1_3",extra=(),request=None,brief=True):
        args=["openssl","s_client","-connect",f"127.0.0.1:{port}",
              "-servername",host,"-verify_hostname",host,"-verify_return_error",
              "-CAfile",str(self.p/"ca.pem"),protocol,"-groups",group,"-ign_eof"]
        if brief: args+=["-brief"]
        if cert:
            args+=["-cert",str(self.p/(cert+".pem")),"-key",str(self.p/(cert+".key"))]
        from matrix_server import verify_transport
        return verify_transport(run(*args,*extra,input=request or f"GET /index.html HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\n\r\n"))

    def good(self,r,marker="WCP_PROTECTED_TEST"):
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertIn("HTTP/1.1 200",r.stdout)
        self.assertIn(marker,r.stdout)
        return r

    def bad(self,r,alert=None):
        self.assertNotIn("HTTP/1.1 200",r.stdout)
        self.assertNotIn("WCP_PROTECTED_TEST",r.stdout)
        self.assertNotRegex(r.stderr.lower(),r"connection refused|unknown option|no such file|certificate verify failed")
        self.assertRegex(r.stderr.lower(),alert or r"alert|handshake failure")

    def test_C01(self):
        self.good(self.probe())
    def test_C02(self):
        self.good(self.probe())
        self.bad(self.probe(cert=None),r"certificate required|handshake failure")
    def test_C03(self):
        self.good(self.probe())
        self.bad(self.probe(cert="foreign-client"),r"unknown ca|certificate unknown|bad certificate")
    def test_C04(self):
        self.good(self.probe())
        self.bad(self.probe(cert="expired"),r"certificate expired|certificate unknown")
    def test_C05(self):
        self.good(self.probe())
        self.bad(self.probe(cert="wrong-eku"),r"unsupported certificate|certificate unknown|bad certificate")
    def test_C06(self):
        self.good(self.probe())
        self.bad(self.probe(port=8462),r"certificate revoked")
    def test_C07(self):
        self.good(self.probe(port=8463,host="default.test",group="X25519:P-384"),"DEFAULT_TEST")
        self.good(self.probe(port=8463,cert="foreign-client"))
        self.bad(self.probe(port=8463,cert="client"),r"unknown ca|certificate unknown|bad certificate")
        self.bad(self.probe(port=8463,host="default.test",group="X25519:P-384",cert="foreign-client"),r"unknown ca|certificate unknown|bad certificate")

    def session(self,port,host,group,cert=None):
        file=self.p/"saved-session.pem"
        file.unlink(missing_ok=True)
        r=self.probe(port=port,host=host,group=group,cert=cert,protocol="-tls1_2",
                     extra=("-sess_out",str(file)),brief=False)
        self.good(r,"DEFAULT_TEST" if host=="default.test" else "WCP_PROTECTED_TEST")
        self.assertTrue(file.is_file(),"No exported session")
        return file

    def test_D01(self):
        s=self.session(8464,"wcp.test","P-256:P-384")
        r=self.probe(port=8464,cert=None,protocol="-tls1_2",brief=False,extra=("-sess_in",str(s)))
        self.good(r)
        self.assertRegex(r.stdout,r"(?m)^Reused, TLSv1\.2")
    def test_D02(self):
        s=self.session(8465,"default.test","X25519:P-384")
        self.good(self.probe(port=8465))
        r=self.probe(port=8465,cert=None,protocol="-tls1_2",brief=False,extra=("-sess_in",str(s)))
        self.bad(r)
    def test_D03(self):
        request="GET /index.html HTTP/1.1\r\nHost: wcp.test\r\nConnection: keep-alive\r\n\r\nGET /index.html HTTP/1.1\r\nHost: wcp.test\r\nConnection: close\r\n\r\n"
        r=self.good(self.probe(request=request))
        self.assertEqual(r.stdout.count("HTTP/1.1 200"),2)
        self.assertEqual(r.stdout.count("WCP_PROTECTED_TEST"),2)
    def test_D04(self):
        def request(i):
            return self.probe(port=8464,cert=None,host="wcp.test" if i%2 else "default.test",
                              group="P-256" if i%2 else "X25519")
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            results=list(pool.map(request,range(16)))
        for i,r in enumerate(results):
            self.good(r,"WCP_PROTECTED_TEST" if i%2 else "DEFAULT_TEST")
            expected="prime256v1" if i%2 else "X25519"
            self.assertIn(expected,r.stderr)
    def test_D05(self):
        self.good(self.probe())
        checked("apache2ctl","graceful")
        time.sleep(1)
        self.good(self.probe())
        self.bad(self.probe(cert=None))
        self.good(self.probe(port=8464,host="default.test",group="X25519",cert=None),"DEFAULT_TEST")

    def post(self,protocol,extra=()):
        body="wcp-post-body-"*800
        request=f"POST /echo.cgi HTTP/1.1\r\nHost: wcp.test\r\nContent-Length: {len(body)}\r\nContent-Type: text/plain\r\nConnection: close\r\n\r\n{body}"
        r=self.probe(port=8466,protocol=protocol,extra=extra,request=request)
        self.good(r,body)
        self.assertIn("VERIFY=SUCCESS",r.stdout)
        self.assertIn("CN=client",r.stdout)
        return r
    def test_E01(self):
        self.post("-tls1_2")
    def test_E02(self):
        self.post("-tls1_3",("-enable_pha",))
    def test_E03(self):
        self.good(self.probe(port=8467,cert=None,request="GET /public/index.html HTTP/1.1\r\nHost: wcp.test\r\nConnection: close\r\n\r\n"),"DEFAULT_TEST")
    def test_E04(self):
        self.good(self.probe(port=8467,cert=None,request="GET /private/index.html HTTP/1.1\r\nHost: wcp.test\r\nConnection: close\r\n\r\n"))
        self.bad(self.probe(port=8469,cert=None))
    def test_E05(self):
        r=self.good(self.probe(request="GET /echo.cgi HTTP/1.1\r\nHost: wcp.test\r\nConnection: close\r\n\r\n"),"TLS=TLSv1.3")
        self.assertIn("VERIFY=SUCCESS",r.stdout)
        self.assertIn("CN=client",r.stdout)

    def test_F01(self):
        import subprocess
        original=self.conf.read_text()
        invalid=original.replace("Groups P-256","Groups WCP_NOT_A_REAL_GROUP",1)
        self.assertNotEqual(original,invalid)
        # Independent foreground process on unused ports and distinct PID/cache.
        invalid=re.sub(r"(?<=\*:)846([1-9])",r"856\1",invalid)
        invalid=invalid.replace("/tmp/wcp-extended-cache","/tmp/wcp-invalid-cache")
        base=Path("/etc/apache2/httpd.conf").read_text()
        base=re.sub(r"(?m)^Include /etc/apache2/ports.conf$","",base)
        base=re.sub(r"(?m)^IncludeOptional /etc/apache2/sites-enabled/\*\.conf$","",base)
        base=base.replace("/tmp/wcp-httpd.pid","/tmp/wcp-invalid.pid")
        base=base.replace("/var/log/apache2/error.log",str(self.p/"invalid-error.log"))
        config=self.p/"invalid.conf"
        config.write_text(base+"\n"+"".join(f"Listen {p}\n" for p in range(8561,8570))+invalid)
        proc=subprocess.Popen(["/opt/wcp-httpd/bin/httpd","-f",str(config),"-DFOREGROUND"],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            out,err=proc.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            proc.terminate()
            proc.communicate(timeout=10)
            self.fail("Invalid group accepted at startup")
        log=self.p/"invalid-error.log"
        self.assertNotEqual(proc.returncode,0)
        self.assertRegex((out+err+(log.read_text() if log.exists() else "")).lower(),r"groups|sslconf|sslopensslconfcmd")

if __name__=="__main__":
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Extended))
    raise SystemExit(2 if result.errors or result.testsRun != 18 or result.skipped else int(not result.wasSuccessful()))
