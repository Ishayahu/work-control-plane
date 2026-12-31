#!/usr/bin/env bash
set -euo pipefail
src=/tmp/httpd-source
prefix=/opt/wcp-httpd
logs=/tmp/wcp-matrix
module="$prefix/modules/mod_ssl.so"
patchfile="$GITHUB_WORKSPACE/patches/apache/2.4.67-vhost-groups.patch"
mkdir -p "$logs"
stop() {
  apache2ctl stop >/dev/null 2>&1 || true
  for i in {1..10}; do
    if ! ps -C httpd -o stat= | grep -q '^[^Z]'; then break; fi
    sleep 1
  done
  if ps -C httpd -o stat= | grep -q '^[^Z]'; then echo "Apache did not stop"; return 2; fi
  rm -f /tmp/wcp-httpd.pid /etc/apache2/sites-enabled/000-wcp-test.conf
}
compile_module() {
  cd "$src"
  make -C modules/ssl -j2 shared-build
  test -s modules/ssl/.libs/mod_ssl.so
}
install_module() {
  stop
  install -m 644 "$src/modules/ssl/.libs/mod_ssl.so" "$module"
  sha256sum "$module"
  apache2ctl -M | grep 'ssl_module (shared)'
}
case "$1" in
build)
  apt-get update
  apt-get install -y git ca-certificates build-essential autoconf automake libtool libtool-bin pkg-config libapr1-dev libaprutil1-dev libpcre2-dev libssl-dev openssl python3 patch binutils procps
  git init "$src"
  cd "$src"
  git remote add origin https://github.com/apache/httpd.git
  if [[ "$APACHE_VERSION" == trunk ]]; then ref="$TRUNK_SHA"; else ref="refs/tags/$APACHE_VERSION"; fi
  git fetch --depth=1 origin "$ref"
  git checkout --detach FETCH_HEAD
  git rev-parse HEAD | tee "$logs/source.sha"
  openssl version | tee "$logs/openssl.version"
  apr_builddir="$(apr-1-config --installbuilddir)"
  apr-1-config --version
  for f in apr_common.m4 find_apr.m4 find_apu.m4; do
    test -r "$apr_builddir/$f" || { echo "Missing APR build file: $apr_builddir/$f"; exit 2; }
  done
  ./buildconf --with-apr=/usr/bin/apr-1-config
  ./configure --prefix="$prefix" --enable-so --with-mpm=prefork --with-apr=/usr/bin/apr-1-config --with-apr-util=/usr/bin/apu-1-config --enable-ssl=shared --enable-socache-shmcb=shared --enable-proxy=shared --enable-proxy-http=shared --enable-cgi=shared --enable-mime=shared --enable-dir=shared --enable-authz-core=shared --enable-authz-host=shared --enable-env=shared --enable-setenvif=shared
  make -j2
  make install
  mkdir -p /etc/apache2/sites-enabled /var/log/apache2
  touch /etc/apache2/ports.conf
  mkdir -p "$prefix/logs"
  cat >/usr/local/bin/apache2ctl <<'EOF'
#!/bin/sh
case "$1" in
configtest) exec /opt/wcp-httpd/bin/httpd -f /etc/apache2/httpd.conf -t;;
start|stop|graceful) exec /opt/wcp-httpd/bin/httpd -f /etc/apache2/httpd.conf -k "$1";;
*) exec /opt/wcp-httpd/bin/httpd -f /etc/apache2/httpd.conf "$@";;
esac
EOF
  chmod +x /usr/local/bin/apache2ctl
  {
    echo "ServerRoot $prefix"
    echo "ServerName localhost"
    echo "PidFile /tmp/wcp-httpd.pid"
    echo "ErrorLog /var/log/apache2/error.log"
    echo "LogLevel debug"
    for m in mpm_prefork unixd authn_core authz_core authz_host log_config mime dir env setenvif socache_shmcb ssl proxy proxy_http cgi; do
      if [[ -f "$prefix/modules/mod_$m.so" ]]; then echo "LoadModule ${m}_module modules/mod_$m.so"; fi
    done
    echo "User www-data"
    echo "Group www-data"
    echo "TypesConfig conf/mime.types"
    echo "Include /etc/apache2/ports.conf"
    echo "IncludeOptional /etc/apache2/sites-enabled/*.conf"
  } >/etc/apache2/httpd.conf
  apache2ctl -v
  test -s "$module"
  cp "$module" "$logs/original-mod_ssl.so"
  ;;
original|patched)
  variant="$1"
  result=0
  for mode in 0 1 extended; do
    stop
    expected=18
    testfile=tests/tls/test_groups.py
    if [[ "$mode" == 1 ]]; then expected=2; fi
    if [[ "$mode" == extended ]]; then testfile=tests/tls/test_extended.py; fi
    rc=0
    GROUPS_GLOBAL="$mode" python3 "$testfile" >"$logs/$variant-$mode.log" 2>&1 || rc=$?
    cat "$logs/$variant-$mode.log"
    grep -Eq "Ran $expected tests" "$logs/$variant-$mode.log" || rc=2
    if (( rc > result )); then result=$rc; fi
  done
  stop
  cp /var/log/apache2/error.log "$logs/$variant-error.log"
  echo "$result" >"$logs/$variant.status"
  if [[ "$variant" == original && "$result" == 1 ]]; then exit 0; fi
  exit "$result"
  ;;
patch)
  cd "$src"
  patch -p1 --fuzz=0 < "$patchfile"
  compile_module
  strings modules/ssl/.libs/mod_ssl.so >"$logs/patched.strings"
  grep -F 'Failed to apply configured TLS groups' "$logs/patched.strings"
  if cmp -s "$logs/original-mod_ssl.so" modules/ssl/.libs/mod_ssl.so; then exit 2; fi
  install_module
  ;;
fault|guard)
  cd "$src"
  kernel="$src/modules/ssl/ssl_engine_kernel.c"
  cp "$kernel" /tmp/wcp-kernel-patched.c
  cp "$module" /tmp/wcp-module-patched.so
  trap 'cp /tmp/wcp-kernel-patched.c "$kernel"; stop; cp /tmp/wcp-module-patched.so "$module"' EXIT
  if [[ "$1" == fault ]]; then
  # F02: force failure only at the newly introduced API call; verify log and fallback.
  python3 - <<'PY'
from pathlib import Path
p=Path("modules/ssl/ssl_engine_kernel.c")
s=p.read_text()
old="!SSL_set1_groups_list(ssl, param->value)"
assert s.count(old)==1
p.write_text(s.replace(old,"1 /* forced failure, test build only */"))
PY
  compile_module
  install_module
  cp /var/log/apache2/error.log "$logs/pre-fault-error.log"
  : > /var/log/apache2/error.log
  cd "$GITHUB_WORKSPACE"
  PYTHONPATH=tests/tls python3 - <<'PY' | tee "$logs/F02.log"
from test_groups import Groups
try:
    Groups.setUpClass()
    t=Groups()
    t.configure("", "SSLOpenSSLConfCmd Groups P-256")
    t.accept("X25519")
finally:
    Groups.doClassCleanups()
PY
  grep -F 'Failed to apply configured TLS groups' /var/log/apache2/error.log
  echo "F02 PASS (injected failure)" | tee "$logs/F02.status"
  else
  cd "$src"
  # F03: force the feature guard off, using the same headers/library.
  python3 - <<'PY'
from pathlib import Path
p=Path("modules/ssl/ssl_engine_kernel.c")
s=Path("/tmp/wcp-kernel-patched.c").read_text()
old="#if defined(HAVE_SSL_CONF_CMD) && defined(SSL_set1_groups_list)"
assert s.count(old)==1
p.write_text(s.replace(old,"#if 0 /* simulate unavailable API guard */"))
PY
  compile_module
  strings modules/ssl/.libs/mod_ssl.so >"$logs/guard-disabled.strings"
  if grep -Fq 'Failed to apply configured TLS groups' "$logs/guard-disabled.strings"; then exit 1; fi
  echo "F03 PASS (guard-disabled compilation; not a legacy library test)" | tee "$logs/F03.status"
  fi
  ;;
*) exit 2;;
esac
