"""Foreground process lifecycle for the isolated source-build matrix."""
import os
import socket
import subprocess
import time
from pathlib import Path

def start(cls, ports):
    log=Path("/tmp/wcp-matrix") / ("startup-"+str(time.time_ns())+".log")
    with log.open("w") as out:
        proc=subprocess.Popen(["/opt/wcp-httpd/bin/httpd","-f","/etc/apache2/httpd.conf","-DFOREGROUND"],stdout=out,stderr=out,start_new_session=True)
    def cleanup():
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
    cls.addClassCleanup(cleanup)
    deadline=time.monotonic()+10
    while time.monotonic()<deadline:
        if proc.poll() is not None:
            break
        try:
            for port in ports:
                with socket.create_connection(("127.0.0.1",port),timeout=.3):
                    pass
            return
        except OSError:
            time.sleep(.1)
    error=Path("/var/log/apache2/error.log")
    raise RuntimeError("Apache readiness failed: "+log.read_text()+ (error.read_text()[-12000:] if error.exists() else ""))

def verify_transport(r):
    if any(x in r.stderr.lower() for x in ("connection refused","connect:errno=","unknown option","no such file","certificate verify failed")):
        raise RuntimeError("Test infrastructure failure: "+r.stderr)
    return r
