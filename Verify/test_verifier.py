"""Test-only stdlib HTTP contract fixture. This is deliberately NOT the Rails app."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import subprocess
import sys
import threading
import time
from urllib.parse import urlsplit, parse_qs, unquote

def run(mutant):
    quantities = [1000,389,4,640,1530,94]
    rows = {f"R-{i}":dict(code=f"R-{i}", product=f"fixture-{i}", quantity=q,
             state="pending", checked=None, faults=None, lock_version=0,
             quota=min(q,max(5,(q+19)//20))) for i,q in enumerate(quantities)}
    history = []
    lock = threading.Lock()
    # R-0, R-1 and R-2 cover exact rate, excess faults and a small lot.
    # R-3 is the first pending lot when the verifier sends the competing pair.
    pair = threading.Barrier(2, timeout=5)
    participants = 0
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def send(self,status,payload):
            raw=(payload if isinstance(payload,str) else json.dumps(payload)).encode()
            self.send_response(status)
            self.send_header("Content-Type","text/html" if isinstance(payload,str) else "application/json")
            self.send_header("Content-Length",str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
        def do_GET(self):
            url=urlsplit(self.path); path=url.path; query=parse_qs(url.query)
            with lock:
                if path=="/":
                    self.send(200,'<meta name="csrf-token" content="fixture">来料抽样 已放行 隔离复查 '+' '.join(rows))
                elif path=="/history": self.send(200,history)
                elif path=="/data": self.send(200,[r for r in rows.values() if all(r[k]==v[0] for k,v in query.items())])
                else: self.send(404,{})
        def do_POST(self):
            nonlocal participants
            data=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if self.headers.get("X-CSRF-Token")!="fixture": return self.send(422,{})
            code=unquote(urlsplit(self.path).path.split("/")[2])
            with lock:
                race = rows["R-3"]
                join = (code == "R-3" and participants < 2 and race["state"] == "pending"
                        and data.get("version") == race["lock_version"]
                        and type(data.get("checked")) is int and data["checked"] == race["quota"]
                        and type(data.get("faults")) is int and data["faults"] in (0, 1))
                if join:
                    participants += 1
            if join:
                # The peer needs the same state lock. Wait outside it, once per caller.
                try:
                    pair.wait()
                except threading.BrokenBarrierError:
                    return self.send(503, {"error": "fixture race partner timed out"})
                # Both handlers are now live. Span a Windows coarse monotonic clock
                # tick so very fast loopback responses cannot round to zero overlap.
                time.sleep(0.032)
            with lock:
                row=rows.get(code)
                if row is None: return self.send(404,{})
                if row["state"]!="pending" or data["version"]!=row["lock_version"]: return self.send(409,{})
                qty,bad=data["checked"],data["faults"]
                if type(qty) is not int or type(bad) is not int or not row["quota"]<=qty<=row["quantity"] or not 0<=bad<=qty: return self.send(422,{})
                result="pass" if bad*100<=qty*2 else "hold"
                row.update(checked=qty,faults=bad,state=result,lock_version=row["lock_version"]+1)
                history.append(dict(code=code,checked=(0 if mutant=="audit-checked" else qty),faults=(0 if mutant=="audit-faults" else bad),result=result))
                self.send(200,row)
    server = ThreadingHTTPServer(("127.0.0.1",0),Handler)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    try:
        check=subprocess.run([sys.executable,"Verify/check.py",str(server.server_port)],capture_output=True,text=True,timeout=45)
        print(f"fixture {mutant or 'valid'} exit={check.returncode}")
        print(check.stdout.splitlines()[-1] if check.stdout else "(no stdout)")
        if check.returncode: print(check.stderr.splitlines()[-1] if check.stderr else "(no stderr)")
        if mutant:
            assert check.returncode != 0 and "audit records" in check.stderr
        else:
            assert check.returncode == 0
            assert participants == 2 and not pair.broken
            overlap, = [line for line in check.stdout.splitlines()
                        if line.startswith("INFO client request interval overlap:")]
            print(overlap)
    finally: server.shutdown();server.server_close()

run(None)
run("audit-checked")
run("audit-faults")
