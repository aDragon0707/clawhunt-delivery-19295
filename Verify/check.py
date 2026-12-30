"""Black-box acceptance tests. Run against a fresh, disposable workspace."""
import argparse
import concurrent.futures
import http.cookiejar
import json
import pathlib
import re
import sqlite3
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

parser = argparse.ArgumentParser()
parser.add_argument("port", type=int)
parser.add_argument("--baseline", action="store_true")
parser.add_argument("--sqlite-db", type=pathlib.Path,
                    help="Optional path to the running app's disposable SQLite DB; exercise lock handling.")
args = parser.parse_args()
base = f"http://127.0.0.1:{args.port}"
count = 0


def ok(cond, title):
    global count
    if not cond:
        raise AssertionError(title)
    count += 1
    print("PASS", title)


class Client:
    def __init__(self):
        self.opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.page()

    def page(self):
        html = self.opener.open(base + "/", timeout=15).read().decode()
        self.token = re.search(r'name="csrf-token" content="([^"]+)"', html).group(1)
        return html

    def request(self, path, data=None, csrf="valid"):
        headers = {"Accept": "application/json", "Content-Type": "application/json"}
        if csrf != "missing":
            headers["X-CSRF-Token"] = self.token if csrf == "valid" else "invalid"
        request = urllib.request.Request(base + path,
            data=None if data is None else json.dumps(data).encode(), headers=headers)
        try:
            response = self.opener.open(request, timeout=15)
        except urllib.error.HTTPError as ex:
            response = ex
        with response:
            body = response.read().decode()
            if body.startswith(("{", "[")):
                body = json.loads(body)
            return response.status, body

    def get(self, path):
        status, body = self.request(path)
        if status != 200:
            raise AssertionError((path, status, body))
        return body

    def post(self, row, checked, faults, version=None, csrf="valid"):
        code = urllib.parse.quote(row["code"], safe="")
        return self.request(f"/lots/{code}/examine",
            {"checked": checked, "faults": faults,
             "version": row["lock_version"] if version is None else version}, csrf)


LOT_FIELDS = ("code", "product", "quantity", "state", "checked", "faults", "lock_version", "quota")
AUDIT_FIELDS = ("code", "checked", "faults", "result")


def project(row, fields):
    # Read all contract fields; irrelevant extensions must not reject a valid implementation.
    return {field: row[field] for field in fields}


def snapshots(rows):
    projected = [project(row, LOT_FIELDS) for row in rows]
    if len({row["code"] for row in projected}) != len(projected):
        raise AssertionError("duplicate lot codes in HTTP response")
    return sorted(projected, key=lambda row: row["code"])


client = Client()
html = client.page()
baseline = snapshots(client.get("/data"))
ok(len(baseline) >= 4, "seed read")
start = time.monotonic()
for _ in range(8):
    client.get("/data")
ok(time.monotonic() - start < 8, "eight local reads below 8 s")
if args.baseline:
    print("baseline read OK")
    raise SystemExit(0)

ok("来料抽样" in html and all(r["code"] in html for r in baseline), "rendered table")
for row in baseline:
    ok(row["quota"] == min(row["quantity"], max(5, (row["quantity"] + 19) // 20)),
       "quota " + row["code"])
ok(client.get("/history") == [], "empty audit")
ok(len(baseline) >= (6 if args.sqlite_db else 4),
   "fixture has enough lots for requested scenarios")
ok(all(r["state"] == "pending" for r in baseline), "fresh disposable fixture")
expected = {r["code"]: dict(r) for r in baseline}
audit = []


def verify_state(title):
    actual = snapshots(client.get("/data"))
    ok(actual == [expected[r["code"]] for r in baseline], title + ": exact full lot snapshots")
    ok([project(r, AUDIT_FIELDS) for r in client.get("/history")] == audit,
       title + ": exact ordered audit records")


def check_status(result, want, title):
    code, body = result
    ok(code == want, f"{title}: expected {want}, got {code}")
    return body


def rejected(row, checked, faults, want, title, **kwargs):
    check_status(client.post(row, checked, faults, **kwargs), want, title)
    verify_state(title)


def accepted(row, checked, faults, response, title):
    outcome = "pass" if faults * 100 <= checked * 2 else "hold"
    updated = dict(row, checked=checked, faults=faults, state=outcome,
                   lock_version=row["lock_version"] + 1)
    expected[row["code"]] = updated
    audit.append({"code": row["code"], "checked": checked, "faults": faults, "result": outcome})
    body = check_status(response, 200, title)
    ok(project(body, LOT_FIELDS) == updated, title + ": exact response snapshot")
    verify_state(title)


# Select cases from the current fixture rather than hard-coding identifiers.
exact = next(r for r in baseline if 50 * ((r["quota"] + 49) // 50) <= r["quantity"])
checked = 50 * ((exact["quota"] + 49) // 50)
for qty, bad, label in [
    (exact["quota"] - 1, 0, "sample below quota"),
    (exact["quantity"] + 1, 0, "sample above lot"),
    (checked, checked + 1, "faults above sample"),
    (checked, -1, "negative faults"),
    (str(checked) + ".0", 1, "decimal sample"),
    (checked, "x", "invalid faults"),
]:
    rejected(exact, qty, bad, 422, label)
rejected(exact, checked, 1, 409, "stale revision", version=exact["lock_version"] + 7)
rejected(dict(exact, code="UNKNOWN-TEST-LOT"), checked, 1, 404, "unknown lot")
for csrf in ("missing", "invalid"):
    rejected(exact, checked, 0, 422, csrf + " CSRF", csrf=csrf)

accepted(exact, checked, checked // 50, client.post(exact, checked, checked // 50),
         "exact two percent")
rejected(exact, checked, 2, 409, "stale replay")
rejected(expected[exact["code"]], checked, 0, 409, "replay with current revision")

hold = next(r for r in baseline if r["code"] != exact["code"] and r["quantity"] >= 5)
checked = hold["quota"]
bad = checked // 50 + 1
accepted(hold, checked, bad, client.post(hold, checked, bad), "reject above limit")
# Tiny lot: quota is capped by total quantity, not by the minimum of five.
tiny = next(r for r in baseline if r["quantity"] < 5 and expected[r["code"]]["state"] == "pending")
accepted(tiny, tiny["quantity"], 0, client.post(tiny, tiny["quantity"], 0), "tiny lot")


def verify_filters():
    for state in ("pass", "hold", "pending"):
        ok(snapshots(client.get("/data?state=" + state)) ==
           [expected[r["code"]] for r in baseline if expected[r["code"]]["state"] == state],
           "exact state filter " + state)
    for row in baseline:
        ok(snapshots(client.get("/data?code=" + urllib.parse.quote(row["code"], safe=""))) ==
           [expected[row["code"]]], "exact code filter " + row["code"])


verify_filters()
ok("已放行" in client.page() and "隔离复查" in client.page(), "updated HTML")

# Independent cookie/CSRF sessions send two requests to the same lot concurrently.
# Barrier aligns client attempts, but does not claim parallel DB-write execution.
remaining = [r for r in baseline if expected[r["code"]]["state"] == "pending"]
ok(len(remaining) >= (3 if args.sqlite_db else 1),
   "fresh pending lots remain for concurrent and requested lock tests")
race = remaining[0]
barrier = threading.Barrier(2, timeout=5)


def race_post(c, faults):
    barrier.wait()
    start = time.monotonic()
    response = c.post(race, race["quota"], faults)
    return faults, response, start, time.monotonic()


sessions = (Client(), Client())
with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
    tasks = [pool.submit(race_post, c, faults) for c, faults in zip(sessions, (0, 1))]
    outcomes = [task.result(timeout=20) for task in tasks]
ok(sorted(result[1][0] for result in outcomes) == [200, 409],
   "simultaneous same-lot attempts: one success, one conflict")
winner = next(result for result in outcomes if result[1][0] == 200)
accepted(race, race["quota"], winner[0], winner[1], "concurrent winner")
overlap = max(0.0, min(x[3] for x in outcomes) - max(x[2] for x in outcomes))
ok(overlap > 0, "client request intervals overlapped (otherwise concurrency inconclusive)")
print(f"INFO client request interval overlap: {overlap * 1000:.1f}ms")
rejected(race, race["quota"], 0, 409, "concurrent loser replay")
rejected(expected[race["code"]], race["quota"], 0, 409, "current revision replay")

if args.sqlite_db is not None:
    # SQLite lock injection is deliberately opt-in and scoped to a disposable current DB.
    db = args.sqlite_db.resolve()
    if not db.is_file():
        raise AssertionError("Provide the running application's existing disposable DB file")
    con = sqlite3.connect(db, isolation_level=None, timeout=1)
    try:
        # Match the running fixture using a read-only query before acquiring a lock.
        db_fields = LOT_FIELDS[:-1]  # quota is computed, not a DB column
        db_rows = [dict(zip(db_fields, row)) for row in con.execute(
            "SELECT code, product, quantity, state, checked, faults, lock_version FROM lots ORDER BY code")]
        ok(db_rows == [project(expected[r["code"]], db_fields) for r in baseline],
           "database current state matches HTTP fixture")
        db_audit = [dict(zip(AUDIT_FIELDS, row)) for row in con.execute(
            "SELECT lots.code, inspections.checked, inspections.faults, inspections.result "
            "FROM inspections JOIN lots ON inspections.lot_id = lots.id ORDER BY inspections.id")]
        ok(db_audit == audit, "database current audit matches HTTP fixture")
        waiting = remaining[1]
        timed_out = remaining[2]

        def lock_test(row, short):
            c = Client()  # acquire token before locking
            started = threading.Event()
            def request():
                begin = time.monotonic()
                started.set()
                response = c.post(row, row["quota"], 0)
                return response, time.monotonic() - begin
            con.execute("BEGIN IMMEDIATE")
            try:
                with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                    future = pool.submit(request)
                    ok(started.wait(2), "lock test request started")
                    if short:
                        time.sleep(0.45)
                        ok(not future.done(), "write blocked by held SQLite lock")
                        con.execute("ROLLBACK")
                    result, elapsed = future.result(timeout=12)
            finally:
                if con.in_transaction:
                    con.execute("ROLLBACK")
            print(f"INFO lock-test elapsed: {elapsed:.3f}s")
            return result, elapsed

        result, elapsed = lock_test(waiting, True)
        accepted(waiting, waiting["quota"], 0, result, "short lock retry succeeds")
        result, elapsed = lock_test(timed_out, False)
        check_status(result, 503, "held lock exceeding configured 6000ms")
        ok(elapsed >= 5.5, "busy timeout waits near configured limit")
        verify_state("lock timeout leaves no partial writes")
        accepted(timed_out, timed_out["quota"], 0,
                 client.post(timed_out, timed_out["quota"], 0), "retry after release")
    finally:
        con.close()
else:
    print("SKIP SQLite lock injection: supply --sqlite-db for the disposable current DB")

verify_filters()
print(count, "checks passed")
