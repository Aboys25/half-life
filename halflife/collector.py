"""The birth-cohort collector. See PROTOCOL.md — locked before this ran.

One megafilter poll enrolls newborn Solana pools (never trending: a
trending list is pools that already survived), then due follow-up checks
at ages 1/3/6/12/24/72h from birth, oldest first, under a hard per-run
call cap. HTTP 429 stops the run on the spot and is recorded. Every record
is appended to a hash-chained log the moment it exists, so a killed run
loses nothing already observed and timestamps cannot be quietly rewritten.

Transport is injected: ``HALF_LIFE_TRANSPORT_CMD`` (a command taking an
``/api/v3/...`` path and printing ``{"status": int, "body": ...}``) or the
reader's own ``COINGECKO_API_KEY``. No key lives in this repo. A fresh
clone never needs the collector at all — ``build`` works from the committed
dataset.
"""

import fcntl
import hashlib
import json
import os
import shlex
import subprocess
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from .util import clean_name, utc_now_iso

CHECK_AGES_HOURS = (1, 3, 6, 12, 24, 72)
ENROLL_PARAMS = {"page": 1, "networks": "solana", "pool_created_hour_max": 1,
                 "reserve_in_usd_min": 500, "sort": "pool_created_at_desc",
                 "include": "base_token,quote_token,dex"}
MAX_ENROLL_AGE_MINUTES = 30
MAX_ENROLL_PER_POLL = 20
# (aggregate minutes, bar limit) per check age; windows are cumulative from
# enrollment and pinned with before_timestamp, so late checks read the same
# bars prompt ones would have.
BARS = {1: (1, 180), 3: (5, 120), 6: (5, 200), 12: (15, 120),
        24: (15, 200), 72: (15, 320)}
TERMINAL = ("dead", "migrated_or_withdrawn")


class RateLimited(Exception):
    pass


def parse_iso(text):
    return datetime.fromisoformat(str(text).replace("Z", "+00:00")) \
        .astimezone(timezone.utc)


def _float(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


class Transport:
    """Call counter + spacing fence + 429 hard stop, over an injected path."""

    def __init__(self, cmd=None, api_key=None, min_spacing=1.05, fetch=None):
        self.cmd = cmd or os.environ.get("HALF_LIFE_TRANSPORT_CMD")
        self.api_key = api_key or os.environ.get("COINGECKO_API_KEY")
        self.min_spacing, self.calls, self._last = min_spacing, 0, 0.0
        self._fetch = fetch  # tests inject here

    def get(self, path, params=None):
        if params:
            path += "?" + urlencode(sorted(params.items()))
        wait = self._last + self.min_spacing - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        self._last = time.monotonic()
        self.calls += 1
        if self._fetch is not None:
            status, body = self._fetch(path)
        elif self.cmd:
            out = subprocess.run(shlex.split(self.cmd) + [path],
                                 capture_output=True, text=True, timeout=55)
            try:
                envelope = json.loads(out.stdout)
                status, body = envelope["status"], envelope["body"]
            except (ValueError, KeyError, TypeError):
                # A dead transport (e.g. egress proxy tunnel timeout in
                # the helper) prints no envelope; surface its last stderr
                # line instead of masking it as a JSONDecodeError on an
                # empty string, so the run record names the real cause.
                lines = [l.strip() for l in out.stderr.splitlines()
                         if l.strip()]
                detail = lines[-1][:160] if lines else "no stderr"
                raise RuntimeError(
                    f"transport failed rc={out.returncode}: {detail}"
                ) from None
        elif self.api_key:
            req = urllib.request.Request(
                "https://pro-api.coingecko.com" + path,
                headers={"x-cg-pro-api-key": self.api_key,
                         "Accept": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=30) as resp:
                    status, body = resp.status, json.load(resp)
            except urllib.error.HTTPError as e:
                status, body = e.code, e.read().decode("utf-8", "replace")[:500]
        else:
            raise RuntimeError("collector needs HALF_LIFE_TRANSPORT_CMD or "
                               "your own COINGECKO_API_KEY; building the "
                               "published dataset needs neither")
        if status == 429:
            raise RateLimited(path.split("?")[0])
        return status, body


class CohortLog:
    """Append-only, hash-chained. One record per enrollment/check/run."""

    def __init__(self, path):
        self.path = path
        self.records = []
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                self.records = [json.loads(l) for l in fh if l.strip()]

    def _resync_locked(self) -> None:
        """Re-read the whole log under the append lock: another process may have appended."""
        if not os.path.exists(self.path):
            self.records = []
            return
        with open(self.path, encoding="utf-8") as fh:
            self.records = [json.loads(line) for line in fh if line.strip()]

    def append(self, record):
        # Serialized appends: an exclusive flock on <log>.lock makes two processes append one
        # after another from the true head, so the hash chain cannot fork. The lock is advisory
        # and the OS releases it when a process dies; the second process waits, then appends.
        lock_path = self.path + ".lock"
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        with open(lock_path, "a", encoding="utf-8") as lock_fh:
            fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX)
            try:
                self._resync_locked()
                record = dict(record)
                record["seq"] = len(self.records) + 1
                record["prev_hash"] = self.records[-1]["hash"] if self.records else None
                record["hash"] = hashlib.sha256(json.dumps(
                    record, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
                with open(self.path, "a", encoding="utf-8") as fh:
                    fh.write(json.dumps(record, ensure_ascii=False) + "\n")
                    fh.flush()
                    os.fsync(fh.fileno())
                self.records.append(record)
            finally:
                fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)
        return record

    def verify(self):
        prev = None
        for i, r in enumerate(self.records, 1):
            body = {k: v for k, v in r.items() if k != "hash"}
            digest = hashlib.sha256(json.dumps(
                body, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
            if r.get("seq") != i or r.get("prev_hash") != prev or digest != r["hash"]:
                return False, f"chain broken at seq {i}"
            prev = r["hash"]
        return True, f"{len(self.records)} records, chain valid"


def classify_check(price0, reserve0, min_low, bars, reserve_now, pool_gone=False):
    """PROTOCOL.md outcomes, exactly. Returns (outcome, leg, reason).

    dead: price low <=50% of P0, or reserve <=50% of R0 with the price low
    down at least 25%. migrated_or_withdrawn: reserve halved without that
    price distress (including no price path at all) — the migration shape,
    censored in the primary curve, death in the sensitivity curve.
    unobservable is never alive.
    """
    price_drop = None if (min_low is None or not price0) \
        else (price0 - min_low) / price0 * 100
    reserve_halved = reserve_now is not None and bool(reserve0) \
        and reserve_now <= 0.5 * reserve0
    if price_drop is not None and price_drop >= 50:
        return "dead", "price+reserve" if reserve_halved else "price", None
    if reserve_halved and price_drop is not None and price_drop >= 25:
        return "dead", "reserve_with_price_distress", None
    if reserve_halved:
        return ("migrated_or_withdrawn", "reserve_only",
                "reserve at most half of enrollment without 25% price "
                "distress" + ("; no price path observed" if not bars else ""))
    if bars and not pool_gone:
        return "alive", None, None
    return ("unobservable", None,
            "pool detail gone" if pool_gone else
            "no OHLCV bars in window: the price path was not observed")


def _rel(item, kind):
    data = ((item.get("relationships") or {}).get(kind) or {}).get("data") or {}
    ident = data.get("id")
    return ident[len("solana_"):] if ident and ident.startswith("solana_") else ident


def enrollment_from_item(item, now):
    a = item.get("attributes") or {}
    address, created = a.get("address"), a.get("pool_created_at")
    price, reserve = _float(a.get("base_token_price_usd")), _float(a.get("reserve_in_usd"))
    if not address or not created or not price or not reserve or price <= 0 or reserve <= 0:
        return None
    age_min = (now - parse_iso(created)).total_seconds() / 60
    if age_min < -5 or age_min > MAX_ENROLL_AGE_MINUTES:
        return None
    vol = a.get("volume_usd") or {}
    tx = (a.get("transactions") or {}).get("h1") or {}
    return {
        "type": "enrollment", "enrolled_at_utc": utc_now_iso(now),
        "pool_address": address, "pool_name": clean_name(a.get("name")),
        "dex": _rel(item, "dex"), "base_token_id": _rel(item, "base_token"),
        "pool_created_at_utc": created,
        "enrollment_age_minutes": round(max(age_min, 0.0), 2),
        "price_usd": price, "reserve_usd": reserve,
        "fdv_usd": _float(a.get("fdv_usd")),
        "volume_h1_usd": _float(vol.get("h1")),
        "buys_h1": tx.get("buys"), "sells_h1": tx.get("sells"),
        "unique_traders_h1": tx.get("unique_traders"),
        # Constant-product estimate, one side ~R/2; an estimate, not a quote.
        "exit_impact_500_pct": round(100.0 * 500 / (reserve / 2 + 500), 4),
        "source": {"endpoint": "/api/v3/onchain/pools/megafilter",
                   "params": ENROLL_PARAMS},
        "geckoterminal_url": f"https://www.geckoterminal.com/solana/pools/{address}",
    }


def due_checks(records, now):
    """(due_instant, age, enrollment) oldest first; one check per pool."""
    enrolled = {r["pool_address"]: r for r in records if r["type"] == "enrollment"}
    done, terminal = {}, set()
    for r in records:
        if r["type"] == "check":
            done.setdefault(r["pool_address"], set()).add(r["age_hours"])
            if r["outcome"] in TERMINAL:
                terminal.add(r["pool_address"])
    due = []
    for address, e in enrolled.items():
        if address in terminal:
            continue
        born = parse_iso(e["pool_created_at_utc"])
        for age in CHECK_AGES_HOURS:
            if age in done.get(address, ()):
                continue
            when = born + timedelta(hours=age)
            if when <= now:
                due.append((when, age, e))
            break  # ages in order; never check 24h before 12h exists
    return sorted(due, key=lambda x: x[0])


def run_check(transport, e, age, due_at, now):
    address = e["pool_address"]
    aggregate, limit = BARS[age]
    status, payload = transport.get(
        f"/api/v3/onchain/networks/solana/pools/{address}/ohlcv/minute",
        {"aggregate": aggregate, "limit": limit, "currency": "usd",
         "before_timestamp": int(due_at.timestamp()) + aggregate * 60})
    bars = []
    if status == 200 and isinstance(payload, dict):
        raw = ((payload.get("data") or {}).get("attributes") or {}) \
            .get("ohlcv_list") or []
        start = int(parse_iso(e["enrolled_at_utc"]).timestamp())
        bars = sorted(b for b in raw if start <= b[0] < int(due_at.timestamp()))
    status2, detail = transport.get(
        f"/api/v3/onchain/networks/solana/pools/{address}")
    attrs = ((detail.get("data") or {}).get("attributes") or {}) \
        if isinstance(detail, dict) else {}
    reserve_now = _float(attrs.get("reserve_in_usd"))
    pool_gone = status2 != 200 or not attrs
    min_low = min((b[3] for b in bars), default=None)
    outcome, leg, reason = classify_check(
        e["price_usd"], e["reserve_usd"], min_low, len(bars),
        reserve_now, pool_gone=pool_gone and not bars)
    def drop(ref, val):
        return None if (val is None or not ref) else round((ref - val) / ref * 100, 2)
    return {"type": "check", "pool_address": address, "age_hours": age,
            "due_at_utc": utc_now_iso(due_at), "checked_at_utc": utc_now_iso(now),
            "outcome": outcome, "leg": leg, "reason": reason,
            "evidence": {"ohlcv_bars": len(bars), "min_low_usd": min_low,
                         "price_drop_pct": drop(e["price_usd"], min_low),
                         "reserve_at_check_usd": reserve_now,
                         "reserve_drop_pct": drop(e["reserve_usd"], reserve_now),
                         "price_at_check_usd": _float(attrs.get("base_token_price_usd")),
                         "ohlcv_http": status, "detail_http": status2}}


def collect(log, transport, now=None, max_calls=130):
    now = now or datetime.now(timezone.utc)
    # Lock the whole poll, not just appends: eligibility (what is due and
    # who is enrolled) must be decided under one lock, then re-read from
    # disk, so an overlapping poll cannot pick the same due slot with a
    # stale view. The second poll waits, resyncs, and sees the first run.
    lock_path = log.path + ".poll.lock"
    os.makedirs(os.path.dirname(log.path) or ".", exist_ok=True)
    lock_fh = open(lock_path, "a")
    fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX)
    try:
        log._resync_locked()
        return _collect_locked(log, transport, now, max_calls)
    finally:
        fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)
        lock_fh.close()


def _collect_locked(log, transport, now=None, max_calls=130):
    now = now or datetime.now(timezone.utc)
    enrolled_now, checks_now, stopped, pending = 0, 0, None, None
    fetch_failures = 0
    try:
        try:
            status, payload = transport.get("/api/v3/onchain/pools/megafilter",
                                            ENROLL_PARAMS)
        except (RuntimeError, subprocess.TimeoutExpired) as exc:
            # Egress flap (14 Dec 2026): one dead connection must not kill
            # the whole run. Skip enrollment this poll, still try checks;
            # the gap stays visible in the run record, nothing backfilled.
            status, payload = None, None
            fetch_failures += 1
            stopped = f"enrollment fetch failed: {exc}"[:300] + "; checks attempted"
        known = {r["pool_address"] for r in log.records if r["type"] == "enrollment"}
        if status == 200 and isinstance(payload, dict):
            for item in payload.get("data") or []:
                if enrolled_now >= MAX_ENROLL_PER_POLL:
                    break
                e = enrollment_from_item(item, now)
                if e and e["pool_address"] not in known:
                    log.append(e)
                    known.add(e["pool_address"])
                    enrolled_now += 1
        for due_at, age, e in due_checks(log.records, now):
            if transport.calls + 2 > max_calls:
                stopped = f"per-run call cap {max_calls}; backlog next poll"
                break
            try:
                record = run_check(transport, e, age, due_at, now)
            except (RuntimeError, subprocess.TimeoutExpired):
                # Skip this check: it stays due next poll, no outcome is
                # fabricated. Three in a row means egress is down; stop
                # gracefully with a run record instead of crashing.
                fetch_failures += 1
                if fetch_failures >= 3:
                    stopped = ("transport down: 3 fetch failures; "
                               "run stopped gracefully, checks stay due")
                    break
                continue
            log.append(record)
            checks_now += 1
    except RateLimited as exc:
        stopped = f"HTTP 429 at {exc}; run stopped immediately, no retry"
    except Exception as exc:  # noqa: BLE001 - recorded, then re-raised
        # A crash must still leave a run record: the 2026-12-11T11:50Z poll
        # enrolled 20 and checked 13, then died before its run record, so
        # poll/call accounting silently undercounted it. Record first,
        # re-raise after, so the scheduler still sees the failure.
        stopped = (f"error {type(exc).__name__}: {exc}"[:300]
                   + "; run stopped, records already appended kept")
        pending = exc
    # Recompute from the on-disk log under the poll lock: a stale in-memory
    # snapshot must not attach an old backlog count to this run record.
    log._resync_locked()
    backlog = len(due_checks(log.records, now))
    log.append({"type": "run", "ran_at_utc": utc_now_iso(now),
                "calls": transport.calls, "enrolled": enrolled_now,
                "checks": checks_now, "fetch_failures": fetch_failures,
                "due_backlog_after": backlog,
                "stopped": stopped})
    if pending is not None:
        raise pending
    return {"calls": transport.calls, "enrolled": enrolled_now,
            "checks": checks_now, "fetch_failures": fetch_failures,
            "backlog": backlog, "stopped": stopped}
