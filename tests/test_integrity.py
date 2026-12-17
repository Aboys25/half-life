"""Regression tests from the 2026-12-11 evening audit of the live log.

Three real findings, pinned so they cannot come back: a poll that crashed
mid-run left no run record (poll/call accounting undercounted it); a pool
unobservable at one age was treated as finished even though PROTOCOL.md
keeps following it; collection gaps were nowhere in the published data.
Synthetic records only, no network.
"""

import importlib.util
import multiprocessing as mp
import os
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

from halflife.cohort import collection_integrity, kaplan_meier, pool_rows  # noqa: E402
from halflife.collector import CohortLog, Transport, collect  # noqa: E402
from test_half_life import check, enrollment  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "hl_audit", os.path.join(ROOT, "scripts", "audit.py"))
audit_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(audit_mod)


class TestPollLockEligibility(unittest.TestCase):
    def test_overlapping_polls_do_not_double_check(self):
        # Two polls racing on the same due slot must not both commit a
        # check for it; the second sees the first's record and goes idle.
        with tempfile.TemporaryDirectory() as td:
            log = CohortLog(os.path.join(td, "cohort.jsonl"))
            log.append(enrollment("race1"))
            now = datetime(2026, 12, 11, 9, 30, tzinfo=timezone.utc)

            def fetch(path):
                if "megafilter" in path:
                    return 200, {"data": []}
                if "/ohlcv" in path:
                    return 200, {"data": {"attributes": {"ohlcv_list": []}}}
                if path.endswith("/pools/race1"):
                    return 200, {"data": {"attributes": {"reserve_in_usd": "2000"}}}
                return 200, {"data": []}

            transport = Transport(fetch=fetch, min_spacing=0)
            barrier = threading.Barrier(2)

            def worker():
                barrier.wait()
                collect(log, transport, now=now)

            threads = [threading.Thread(target=worker) for _ in range(2)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            checks = [r for r in log.records
                      if r["type"] == "check" and r["pool_address"] == "race1"]
            runs = [r for r in log.records if r["type"] == "run"]
            self.assertEqual(len(checks), 1)
            self.assertEqual(len(runs), 2)
            self.assertTrue(log.verify()[0])

    def test_run_backlog_recomputed_from_disk_under_lock(self):
        # A check appended by another poll must not leave the run record
        # holding the stale backlog from this process's older snapshot.
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "cohort.jsonl")
            log = CohortLog(path)
            log.append(enrollment("stale"))
            other = CohortLog(path)
            other.append(check("stale", 1, "alive"))
            # log.records is the older snapshot: it lacks the check.
            transport = Transport(fetch=lambda p: (200, {"data": []}),
                                  min_spacing=0)
            result = collect(log, transport,
                             now=datetime(2026, 12, 11, 9, 30, tzinfo=timezone.utc))
            run = log.records[-1]
            self.assertEqual(run["type"], "run")
            self.assertEqual(run["due_backlog_after"], 0)
            self.assertEqual(result["backlog"], 0)
            self.assertTrue(log.verify()[0])


class TestCrashStillRecordsRun(unittest.TestCase):
    def test_exception_appends_run_record_then_reraises(self):
        with tempfile.TemporaryDirectory() as td:
            log = CohortLog(os.path.join(td, "cohort.jsonl"))

            def fetch(path):
                raise ConnectionError("transport died mid-poll")
            with self.assertRaises(ConnectionError):
                collect(log, Transport(fetch=fetch, min_spacing=0),
                        now=datetime(2026, 12, 11, 11, 50,
                                     tzinfo=timezone.utc))
            self.assertEqual(log.records[-1]["type"], "run")
            self.assertIn("ConnectionError", log.records[-1]["stopped"])
            self.assertTrue(log.verify()[0])


class TestDeadTransportNamesItsCause(unittest.TestCase):
    def test_empty_envelope_surfaces_transport_stderr(self):
        # 2026-12-12: egress proxy tunnel timeouts killed the helper
        # before it printed an envelope, and the run record only said
        # "JSONDecodeError: Expecting value: line 1 column 1 (char 0)".
        with tempfile.TemporaryDirectory() as td:
            script = os.path.join(td, "dead_transport.py")
            with open(script, "w", encoding="utf-8") as fh:
                fh.write("import sys\n"
                         "print('urllib.error.URLError: <urlopen error "
                         "timed out>', file=sys.stderr)\n"
                         "sys.exit(2)\n")
            log = CohortLog(os.path.join(td, "cohort.jsonl"))
            transport = Transport(cmd=f"{sys.executable} {script}",
                                  min_spacing=0)
            # 2026-12-14: a dead transport no longer crashes the run
            # (egress flaps killed whole polls); it stops gracefully and
            # the run record still names the real cause.
            result = collect(log, transport,
                             now=datetime(2026, 12, 12, 10, 50,
                                          tzinfo=timezone.utc))
            self.assertEqual(result["fetch_failures"], 1)
            stopped = log.records[-1]["stopped"]
            self.assertIn("transport failed rc=2", stopped)
            self.assertIn("timed out", stopped)
            self.assertNotIn("JSONDecodeError", stopped)
            self.assertTrue(log.verify()[0])


class TestUnobservableIsNotFinished(unittest.TestCase):
    def records(self):
        recs = [enrollment("gap1"), enrollment("gap2"), enrollment("steady")]
        recs += [check("gap1", 1, "unobservable"),
                 check("gap1", 3, "alive"), check("gap1", 6, "dead", "price"),
                 check("gap2", 1, "unobservable"),
                 check("gap2", 3, "unobservable"),
                 check("steady", 1, "alive"), check("steady", 3, "alive"),
                 check("steady", 6, "alive")]
        return recs

    def test_later_check_resolves_status(self):
        by = {r["pool_address"]: r for r in pool_rows(self.records())}
        self.assertEqual(by["gap1"]["status"], "dead")
        self.assertEqual(by["gap1"]["event_interval_hours"], [3, 6])
        self.assertEqual(by["gap2"]["status"], "censored_unobservable")

    def test_known_alive_reenters_next_risk_set(self):
        curve = {p["age_hours"]: p
                 for p in kaplan_meier(pool_rows(self.records()))}
        self.assertEqual(curve[3]["at_risk"], 1)   # only steady known alive@1
        self.assertEqual(curve[6]["at_risk"], 2)   # gap1 measured alive@3
        self.assertEqual(curve[6]["deaths"], 1)


class TestCollectionIntegrity(unittest.TestCase):
    def test_gaps_and_missing_run_record_derived_from_log(self):
        recs = [enrollment("a"),  # enrolled 08:00Z, no run record
                {"type": "run", "ran_at_utc": "2026-12-11T12:00:00Z",
                 "calls": 5, "enrolled": 0, "checks": 0,
                 "due_backlog_after": 0, "stopped": None},
                {"type": "run", "ran_at_utc": "2026-12-11T12:30:00Z",
                 "calls": 5, "enrolled": 0, "checks": 0,
                 "due_backlog_after": 0, "stopped": None}]
        got = collection_integrity(recs)
        self.assertEqual(got["polls"], 3)
        self.assertEqual(got["polls_missing_run_record"],
                         ["2026-12-11T08:00:00Z"])
        self.assertEqual(got["collection_gaps_over_60min"][0]["minutes"], 240.0)

    def test_audit_gate_fails_closed_on_young_cohort(self):
        recs = [enrollment("a"), check("a", 1, "alive")]
        result = audit_mod.audit(
            recs, datetime(2026, 12, 11, 10, 0, tzinfo=timezone.utc),
            (True, "ok"))
        self.assertFalse(result["gate"]["1_collector_continuous_24h"]["pass"])
        self.assertFalse(
            result["gate"]["2_24h_resolved_two_digits_and_curve"]["pass"])
        self.assertIsNone(
            result["gate"]["4_first_priority_project_not_delayed"]["pass"])
        self.assertEqual(result["horizons"]["h24"]["pending_not_yet_due"], 1)


class TestConcurrentAppend(unittest.TestCase):
    def test_two_processes_append_one_chain(self):
        # The cohort chain must not fork when two processes append to the same log.
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "cohort.jsonl")

            def worker(n, barrier):
                from halflife.collector import CohortLog
                log = CohortLog(path)
                # Both workers start from the same initial snapshot, so the
                # test deterministically catches a lost resync (not lost lock).
                barrier.wait()
                for i in range(n):
                    log.append({"type": "check", "pool": "p1", "i": i})

            ctx = mp.get_context("fork")
            barrier = ctx.Barrier(2)
            p1 = ctx.Process(target=worker, args=(20, barrier))
            p2 = ctx.Process(target=worker, args=(20, barrier))
            p1.start()
            p2.start()
            p1.join()
            p2.join()
            self.assertEqual(p1.exitcode, 0)
            self.assertEqual(p2.exitcode, 0)
            log = CohortLog(path)
            ok, msg = log.verify()
            self.assertTrue(ok, msg)
            self.assertEqual(len(log.records), 40)
            self.assertEqual([r["seq"] for r in log.records], list(range(1, 41)))


if __name__ == "__main__":
    unittest.main()
