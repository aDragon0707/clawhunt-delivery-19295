"""Run on a clean Windows Ruby environment. Only synthetic temporary databases are used."""
import argparse
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess as sp
import sys
import tempfile
import time
import traceback

ROOT = Path(__file__).resolve().parents[1]
PROJECT = "19295"
PY = [sys.executable, "-B", "-X", "utf8"]
RUBY = ["ruby"]
parser = argparse.ArgumentParser()
parser.add_argument("--logs", required=True, type=Path)
parser.add_argument("--only", action="append", help="rerun a named local case")
args = parser.parse_args()
if sys.flags.optimize or (os.getenv("GITHUB_ACTIONS") == "true" and args.only):
    raise RuntimeError("CI requires the complete suite and assertions enabled")
logs = args.logs.resolve()
logs.mkdir(parents=True, exist_ok=False)
work = Path(tempfile.mkdtemp(prefix="rails-" + PROJECT + "-")).resolve()
env = {k: v for k, v in os.environ.items() if not k.upper().startswith(
    ("RAILS_", "RACK_", "DATABASE_", "SECRET_", "BUNDLE_", "ACTIONS_", "GITHUB_", "RUBYOPT", "PYTHONOPTIMIZE"))}
env.update(RAILS_ENV="test", RACK_ENV="test", BUNDLE_FROZEN="true", BUNDLE_IGNORE_CONFIG="1",
           PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", NO_PROXY="127.0.0.1,localhost")
records = []


def record(tag, argv, started, code, **details):
    result = dict(name=tag, command=list(map(str, argv)), exit=code,
                  seconds=round(time.monotonic() - started, 3), **details)
    with (logs / "commands.jsonl").open("a", encoding="utf-8") as stream:
        print(json.dumps(result), file=stream)
    print(tag, "exit", code, flush=True)


def command(tag, argv, cwd, expected=0, timeout=160):
    begin = time.monotonic()
    stdout = logs / (tag + ".stdout.log")
    stderr = logs / (tag + ".stderr.log")
    with stdout.open("xb") as out, stderr.open("xb") as err:
        try:
            proc = sp.run(argv, cwd=cwd, env=env, stdout=out, stderr=err,
                          stdin=sp.DEVNULL, timeout=timeout)
        except sp.TimeoutExpired:
            record(tag, argv, begin, 124, timedOut=True)
            raise
        record(tag, argv, begin, proc.returncode, expected=expected)
    if proc.returncode != expected:
        raise RuntimeError(f"{tag}: exit {proc.returncode}, expected {expected}")
    return stdout.read_text("utf-8", errors="replace"), stderr.read_text("utf-8", errors="replace")


def prepare():
    version = "require 'bundler'; puts [RUBY_VERSION, RUBY_PLATFORM, Bundler::VERSION].join(' ')"
    out, _ = command("runtime", RUBY + ["-e", version], ROOT)
    assert out.strip() == "3.3.14 x64-mingw-ucrt 2.5.22", out
    lock = (ROOT / "Reference/Gemfile.lock").read_bytes()
    for name in ("Reference", "Verify/Alternative", "Starter"):
        assert (ROOT / name / "Gemfile.lock").read_bytes() == lock
    (logs / "lock.sha256.log").write_text(hashlib.sha256(lock).hexdigest() + "\n")
    print("Ruby, platform, Bundler and matching lockfiles verified", flush=True)


def fixture():
    out, err = command("fixture", PY + ["Verify/test_verifier.py", "-v"], ROOT)
    if PROJECT == "19296":
        assert "Ran 7 tests" in err and err.rstrip().endswith("OK"), err[-300:]
    else:
        assert all("fixture " + m + " exit=" + c in out for m, c in
                   [("valid", "0"), ("audit-checked", "1"), ("audit-faults", "1")]), out


def ready(process, port):
    end = time.monotonic() + 60
    while time.monotonic() < end:
        if process.poll() is not None:
            raise RuntimeError(f"server exited early: {process.returncode}")
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
            try:
                conn.request("GET", "/data", headers={"Accept": "application/json"})
                response = conn.getresponse()
                body = response.read()
                assert response.status == 200 and len(json.loads(body)) >= 4
                return
            finally:
                conn.close()
        except OSError:
            time.sleep(0.15)
    raise RuntimeError("server readiness timed out")


def exercise(label, source, mode):
    workspace = work / label
    shutil.copytree(ROOT / source, workspace, ignore=shutil.ignore_patterns(
        ".git", ".bundle", "log", "tmp", "storage", "*.sqlite*", "*.db", "vendor"))
    db = workspace / "storage/test.sqlite3"
    db.parent.mkdir()
    assert not db.exists() and db.resolve().is_relative_to(work)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env["PORT"] = str(port)
    command(label + "-setup", RUBY + ["bin/setup"], workspace)
    assert db.is_file() and db.stat().st_size and not (workspace / "storage/local.sqlite3").exists()
    server = RUBY + ["bin/server"]
    begin = time.monotonic()
    with (logs / (label + "-server.stdout.log")).open("xb") as out, \
            (logs / (label + "-server.stderr.log")).open("xb") as err:
        process = sp.Popen(server, cwd=workspace, env=env, stdin=sp.DEVNULL, stdout=out, stderr=err)
        try:
            ready(process, port)
            script = "check_r2.py" if mode == "r2" else "check.py"
            argv = PY + ["Verify/" + script, str(port)]
            if mode == "baseline":
                argv += ["--baseline"]
            elif mode == "locks":
                argv += ["--sqlite-db", str(db)]
            elif mode == "r2":
                argv += ["--db", str(db), "--timeout-ms", "6000"]
            stdout, stderr = command(label, argv, ROOT, expected=1 if mode == "negative" else 0)
            assert process.poll() is None
            assert "PASS seed read" in stdout or mode == "r2"
            if mode == "negative":
                route = "/history" if PROJECT == "19295" else "/ledger"
                assert "PASS eight local reads below 8 s" in stdout
                assert f"AssertionError: ('{route}', 404," in stderr, stderr[-500:]
                assert "checks passed" not in stdout
            elif mode == "baseline":
                assert "baseline read OK" in stdout
            elif mode == "r2":
                assert stdout.count("PASS ") == 6 and "SKIP" not in stdout
                assert "external SQLite lock timeout, no mutation, retry succeeds" in stdout
            else:
                assert re.search(r"\d+ checks passed\s*$", stdout), stdout[-200:]
                if mode == "locks":
                    assert "SKIP" not in stdout and "client request interval overlap" in stdout
                    assert stdout.count("INFO lock-test elapsed:") == 2
                    assert "lock timeout leaves no partial writes" in stdout
        finally:
            alive = process.poll() is None
            if alive:
                process.terminate()
            try:
                process.wait(10)
            except sp.TimeoutExpired:
                process.kill()
                process.wait(10)
            record(label + "-server", server, begin, process.returncode, stoppedByHarness=alive, port=port)


def main():
    prepare()
    cases = {"fixture": None, "starter-baseline": ("Starter", "baseline"),
             "starter-full": ("Starter", "negative")}
    for tag, source in (("reference", "Reference"), ("alternative", "Verify/Alternative")):
        cases[tag + "-full"] = (source, "locks" if PROJECT == "19295" else "business")
        if PROJECT == "19296":
            cases[tag + "-r2"] = (source, "r2")
    if args.only and not set(args.only) <= cases.keys():
        raise RuntimeError("unknown case")
    for name, case in cases.items():
        if args.only and name not in args.only:
            continue
        try:
            if case is None:
                fixture()
            else:
                exercise(name, *case)
            result = "pass"
        except Exception:
            result = "fail"
            (logs / (name + "-failure.log")).write_text(traceback.format_exc(), encoding="utf-8")
        records.append(dict(name=name, result=result))
        print(name, result, flush=True)
        (logs / "summary.json").write_text(json.dumps(dict(
            project=PROJECT, full=not args.only, expected=len(cases), cases=records), indent=2), encoding="utf-8")
    return 0 if all(row["result"] == "pass" for row in records) else 1


if __name__ == "__main__":
    sys.exit(main())
