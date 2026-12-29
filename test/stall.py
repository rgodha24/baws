"""A network that loses every packet of a connection's first try. Needs `nft`.

    gen/py test/stall.py

The reference waits until its connect timeout and starts again; ours has a second connection by then.
"""
import http.server, json, os, shutil, subprocess, sys, tempfile, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
if not os.environ.get('INSIDE'):  # A network of its own, where packets can be dropped.
    os.execvp('unshare', ['unshare', '-rn', 'sh', '-c', 'ip link set lo up; INSIDE=1 exec "$@"', 'sh', sys.executable, *sys.argv])
OURS = os.environ.get('OURS') or os.path.join(HERE, '..', 'out', 'baws')
OPENED = []


class Server(http.server.BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    def setup(self): super().setup(); OPENED.append(self.client_address[1])
    def do_POST(self):
        self.rfile.read(int(self.headers['Content-Length'])); out = json.dumps({'TableNames': ['table']}).encode()
        self.send_response(200); self.send_header('Content-Length', str(len(out))); self.end_headers(); self.wfile.write(out)
    def log_message(self, *a): pass


def rules(port, what):
    """`first` loses every other connection, beginning with the first, `all` every one."""
    lose = {'none': '', 'first': f'tcp dport {port} tcp flags & (syn|ack) == syn numgen inc mod 2 0 add @lost {{ tcp sport }} drop', 'all': f'tcp dport {port} drop'}[what]
    subprocess.run(['nft', '-f', '-'], input=f'flush ruleset\ntable ip t {{\n set lost {{ type inet_service; flags dynamic; size 999; }}\n chain c {{ type filter hook input priority 0;\n tcp dport {port} tcp sport @lost drop\n {lose}\n }}\n}}\n', text=True, check=True)


def main():
    s = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Server); s.handle_error = lambda *a: None
    threading.Thread(target=s.serve_forever, daemon=True).start()
    home = tempfile.mkdtemp(dir='/var/tmp'); bad = 0
    # What is lost, the attempts, the connect timeout, then the exit code, the seconds it may take, and the connections that get through.
    cases = [('none', '1', '4', 0, (0, .5), 1), ('first', '1', '4', 0, (.95, 1.6), 1), ('first', '1', '0', 0, (.95, 1.6), 1), ('all', '1', '3', 255, (2.9, 3.6), 0), ('all', '2', '2', 255, (3.9, 6), 0)]
    for lost, tries, limit, code, (least, most), through in cases:
        rules(s.server_port, lost); OPENED.clear(); a = time.time()
        p = subprocess.run([OURS, 'dynamodb', 'list-tables', '--region', 'us-east-1', '--endpoint-url', f'http://127.0.0.1:{s.server_port}', '--cli-connect-timeout', limit], capture_output=True, text=True, timeout=60,
                           env={'PATH': os.environ['PATH'], 'BAWS_FALLBACK': 'off', 'HOME': home, 'AWS_ACCESS_KEY_ID': 'AKIAEXAMPLE', 'AWS_SECRET_ACCESS_KEY': 'x', 'AWS_MAX_ATTEMPTS': tries})
        took = time.time() - a; time.sleep(.1)
        fine = p.returncode == code and least <= took <= most and len(OPENED) == through and ('Connect timeout' in p.stderr if code else 'table' in p.stdout)
        bad += not fine
        print(' ' if fine else '#', f'lost {lost}, {tries} attempts, timeout {limit}: exit {p.returncode} in {took:.2f} s, {len(OPENED)} connections', p.stderr.strip()[:160])
    shutil.rmtree(home)
    print(f'{len(cases)} cases, {len(cases) - bad} the same as expected, {bad} different'); sys.exit(bool(bad))


if __name__ == '__main__': main()
