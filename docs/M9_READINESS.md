# M9 readiness report

Date: 9 December 2026. This report says what was done for production readiness,
what was measured, and what still blocks a production claim.

## Verdict

**VyapaarMate is not production-ready.** The M5–M7 application works and is
tested, but M8 (W1–W5 workflow waves) is not delivered, and several operational
items below are still missing. Details are in `docs/BUILD_HANDOFF.md` and
`DEVELOPMENT_STATUS.md`.

## Done in this pass

### Backup and restore

`tools/db_backup.py` uses SQLite's online backup API, then reads the copy back
and runs `PRAGMA integrity_check` before reporting success.

```
.venv/bin/python tools/db_backup.py backup --out backups/vm.db
.venv/bin/python tools/db_backup.py verify --backup backups/vm.db
.venv/bin/python tools/db_backup.py restore --backup backups/vm.db --db data/vyapaarmate.db --force
```

Drill against the live database (read-only on the source): backup reported
`integrity: ok` with 10 orders, 13 order items, 10 products, 3 customers,
7 stock movements and 20 audit rows. A restore into a new file returned the same
counts (10 orders, 10 products, 20 audits). Tests: `tests/test_backup.py` covers
backup → verify → restore, refusing to overwrite without `--force`, and rejecting
a file that is not a database.

`restore` replaces the target file. Stop the desk and API first. There is no
scheduled backup job and no off-machine copy; that is still on the operator.

### Login throttling

Five wrong passwords for one address from one client within ten minutes return
429 `too_many_attempts` with `retry_after`. A successful login clears the count.
State is in-process only: a restart clears it and two workers do not share it.
Test: `tests/test_api.py::test_login_is_throttled_after_five_wrong_passwords`.

Not done: throttling for any other endpoint, account lockout by user, CAPTCHA,
IP allow-listing, and audit rows for refused logins.

### Logging and traceability

* Uvicorn writes an access line per request.
* Every API response carries `X-Trace-ID`.
* Unhandled errors are logged with the same `trace_id` (`api/main.py`).
* The `audit_events` table records every prepare, approval, rejection,
  cancellation, payment, stock movement, price change and login, with actor and
  business id.
* All errors use one JSON shape with a stable `code`.

Not done: log rotation/retention, shipping logs to a collector, metrics,
dashboards, alerting, uptime checks, slow-query logging.

### Load check

`tools/loadtest.sh` signs in once and sends GET requests with ApacheBench. It
fails loudly if any response is non-2xx.

Result on this machine (API on `127.0.0.1:8601`, throwaway database, one worker,
SQLite):

| Request | Requests | Concurrency | Throughput | p50 | p99 | Non-2xx |
| --- | --- | --- | --- | --- | --- | --- |
| `GET /api/v1/products` (session) | 200 | 10 | 201 req/s | 49 ms | 78 ms | 0 |
| `GET /api/v1/health` (public) | 200 | 10 | 247 req/s | 40 ms | 52 ms | 0 |

These are reads on one laptop. **No write load, no multi-user test, no
long-running soak, no network latency, and no measurement of the SIE call**, which
is the slow external step in `POST /orders`. The database lock introduced for
SQLite correctness serialises requests, so throughput will not scale with
workers.

### Security posture (unchanged from M2/M3 unless noted)

| Item | State |
| --- | --- |
| Password storage | scrypt with per-user salt (`auth/passwords.py`) |
| Session | random token, stored as a digest, HttpOnly cookie, expiry, logout deletes it |
| CSRF | required on every write (`X-CSRF-Token`) |
| Authorization | permission checks per use-case; cross-business reads return 404 |
| SQL | parameterised statements throughout |
| Output escaping | API returns JSON; the PWA escapes every interpolated value |
| Secrets | `.env` only (SIE key), never in git |
| Loopback only | API binds `127.0.0.1`; Streamlit likewise |
| Login throttle | **added** (see above) |
| HTTPS / secure cookie | **missing**; `secure=False` is correct only for local HTTP |
| Dependency audit | not run; versions are pinned in `requirements.txt` |
| Penetration test | not done |
| Staff management, rate limits on writes, session revocation UI | not built |

### Deployment (single machine, local network)

1. Install Python 3.12 and create `.venv`, then `pip install -r requirements.txt`.
2. Put the SIE key in `.env` (optional; without it the matcher runs degraded and
   says so).
3. `python -m database.migrate` to bring `data/vyapaarmate.db` to the latest
   migration.
4. `.venv/bin/python -m api` — API and PWA on `http://127.0.0.1:8600/app/`.
5. `.venv/bin/python -m streamlit run app.py` — the desk on `127.0.0.1:8501`.
6. First visit claims the owner account. Set the password immediately.
7. Back up before any upgrade: `tools/db_backup.py backup`.

For anything beyond one trusted machine you still need: TLS termination, a
secret manager, a real database (M7), a process supervisor, log retention,
monitoring and a tested restore procedure on the target host.

## Hardening added on 9 December 2026 (M9 partial)

* **Security headers** on every API and shell response: `X-Content-Type-Options:
  nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, a strict
  same-origin `Content-Security-Policy` (no third-party script, frame or connect)
  and `Permissions-Policy` denying camera, microphone and geolocation.
* **Secure cookie switch**: `VM_SECURE_COOKIES=1` adds the `Secure` flag to the
  session cookie. It stays off by default because the documented setup is local
  HTTP. A deployment behind TLS must set it.
* Tests: `tests/test_security.py` (3 tests) checks the headers on `/api/v1/health`
  and `/app/`, the cookie's `HttpOnly`/`SameSite` flags without the switch, and
  the `Secure` flag with it.
* Browser check after the change: reloaded the PWA on a signed-in session. The
  shell, CSS, module, and every API read returned 200 and the console stayed
  clean, so the CSP does not block the app.

Still missing for M9: HTTPS termination, HSTS, PostgreSQL backup and restore,
log rotation and shipping, metrics and alerting, CI, multi-worker write load,
real-device and screen-reader testing, and a native-speaker review of Tamil and
Hindi. **Not production-ready.**

## Still blocking a production claim

1. **M7 is done, not production-operated.** PostgreSQL support, migrations, a
   pool and race tests exist (`docs/POSTGRES.md`), but there is no TLS setup, no
   failover, no PostgreSQL backup tool and no multi-worker load test.
2. **M8 W1–W5 are not delivered.** Returns (partial), dispatch/delivery, supplier
   records and payables, credit ageing and statements, and period BI are absent.
   The PWA names Suppliers and Delivery as "Not in this build" rather than
   faking them.
3. **No HTTPS, no multi-process safety, no monitoring, no CI.**
4. **No real-device or user testing.** `docs/UX_TEST.md` is an expert
   walkthrough; `docs/PWA.md` lists what the browser run could not show.
