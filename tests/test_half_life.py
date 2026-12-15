"""Half-Life tests: protocol outcomes, KM/censoring, collector, publishing.

Synthetic pools only — no network, no key. The fresh-clone test copies the
repo's code + committed data to a temp dir and rebuilds there, which is the
exact thing a judge does.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from halflife.cohort import (analyse, kaplan_meier, median_half_life,  # noqa: E402
                             pool_rows)
from halflife.collector import (CohortLog, Transport, classify_check,  # noqa: E402
                                collect, due_checks, enrollment_from_item)
from halflife.publish import build, csv_body, survival_card_svg  # noqa: E402

NOW = datetime(2026, 12, 11, 8, 0, tzinfo=timezone.utc)


def enrollment(addr, born="2026-12-11T07:58:00Z", reserve=2000.0, dex="pump-fun"):
    return {"type": "enrollment", "enrolled_at_utc": "2026-12-11T08:00:00Z",
            "pool_address": addr, "pool_name": addr + " / SOL", "dex": dex,
            "base_token_id": "t", "pool_created_at_utc": born,
            "enrollment_age_minutes": 2.0, "price_usd": 1.0,
            "reserve_usd": reserve, "fdv_usd": 4000.0, "volume_h1_usd": 50.0,
            "buys_h1": 3, "sells_h1": 2, "unique_traders_h1": 4,
            "exit_impact_500_pct": 33.3, "geckoterminal_url": "https://x/" + addr}


def check(addr, age, outcome, leg=None):
    return {"type": "check", "pool_address": addr, "age_hours": age,
            "due_at_utc": "2026-12-11T09:00:00Z",
            "checked_at_utc": "2026-12-11T09:01:00Z", "outcome": outcome,
            "leg": leg, "reason": None,
            "evidence": {"ohlcv_bars": 10, "min_low_usd": .9,
                         "price_drop_pct": 10.0, "reserve_at_check_usd": 1900,
                         "reserve_drop_pct": 5.0, "price_at_check_usd": .95,
                         "ohlcv_http": 200, "detail_http": 200}}


def cohort_records():
    """10 pools: 4 dead@1h, 1 migrated@1h, 1 unobservable@1h, 4 alive;
    of the 4, 2 dead@3h, 2 alive@3h then nothing due."""
    recs = [enrollment(f"p{i}", reserve=600 + i * 900) for i in range(10)]
    recs += [check(f"p{i}", 1, "dead", "price") for i in range(4)]
    recs += [check("p4", 1, "migrated_or_withdrawn", "reserve_only"),
             check("p5", 1, "unobservable")]
    recs += [check(f"p{i}", 1, "alive") for i in range(6, 10)]
    recs += [check("p6", 3, "dead", "price"), check("p7", 3, "dead", "price"),
             check("p8", 3, "alive"), check("p9", 3, "alive")]
    recs.append({"type": "run", "ran_at_utc": "2026-12-11T11:00:00Z",
                 "calls": 21, "enrolled": 10, "checks": 14,
                 "due_backlog_after": 0, "stopped": None})
    return recs


class TestProtocolOutcomes(unittest.TestCase):
    def test_price_death(self):
        self.assertEqual(classify_check(1, 1000, .4, 10, 900)[:2], ("dead", "price"))

    def test_reserve_death_needs_price_distress(self):
        self.assertEqual(classify_check(1, 1000, .7, 10, 400)[0], "dead")

    def test_migration_shape_is_not_death_or_survival(self):
        out, leg, _ = classify_check(1, 1000, .95, 10, 10)
        self.assertEqual((out, leg), ("migrated_or_withdrawn", "reserve_only"))

    def test_no_bars_reserve_halved_is_migration_shaped(self):
        self.assertEqual(classify_check(1, 1000, None, 0, 100)[0],
                         "migrated_or_withdrawn")

    def test_unobservable_never_alive(self):
        self.assertEqual(classify_check(1, 1000, None, 0, 900)[0], "unobservable")
        self.assertEqual(classify_check(1, 1000, None, 0, None, pool_gone=True)[0],
                         "unobservable")

    def test_exactly_half_counts(self):
        self.assertEqual(classify_check(1, 1000, .5, 5, 900)[0], "dead")


class TestKaplanMeier(unittest.TestCase):
    def setUp(self):
        self.rows = pool_rows(cohort_records())

    def test_risk_sets_and_censoring(self):
        p1, p3 = kaplan_meier(self.rows)[:2]
        # 1h: 9 resolved (unobservable excluded from risk, counted), 4 deaths
        self.assertEqual((p1["at_risk"], p1["deaths"], p1["migrated_or_withdrawn"],
                          p1["unobservable"]), (9, 4, 1, 1))
        self.assertAlmostEqual(p1["survival"], 5 / 9, places=4)
        # 3h: only the 4 known alive; 2 deaths -> survival 5/9 * 1/2
        self.assertEqual((p3["at_risk"], p3["deaths"]), (4, 2))
        self.assertAlmostEqual(p3["survival"], 5 / 18, places=4)

    def test_sensitivity_counts_migration_as_death(self):
        p1 = kaplan_meier(self.rows, migration_as_death=True)[0]
        self.assertEqual(p1["deaths"], 5)
        self.assertLess(p1["survival"], kaplan_meier(self.rows)[0]["survival"])

    def test_curve_stops_past_its_data(self):
        points = kaplan_meier(self.rows)
        self.assertIsNone(points[2]["survival"])  # 6h: nothing due yet
        self.assertEqual(points[2]["not_yet_due_or_unchecked"], 2)

    def test_ci_widens_honestly_and_brackets(self):
        p = kaplan_meier(self.rows)[0]
        self.assertLess(p["survival_ci95"][0], p["survival"])
        self.assertGreater(p["survival_ci95"][1], p["survival"])

    def test_median_only_when_crossed(self):
        hl = median_half_life(kaplan_meier(self.rows))
        self.assertEqual(hl["interval_hours"], [1, 3])
        young = pool_rows([enrollment("a"), check("a", 1, "alive")])
        self.assertIsNone(median_half_life(kaplan_meier(young))["hours"])
        self.assertIsNone(median_half_life(kaplan_meier([]))["hours"])

    def test_statuses_and_intervals(self):
        by = {r["pool_address"]: r for r in self.rows}
        self.assertEqual(by["p6"]["event_interval_hours"], [1, 3])
        self.assertEqual(by["p5"]["status"], "censored_unobservable")
        self.assertEqual(by["p5"]["last_known_alive_hours"], 0)
        self.assertEqual(by["p8"]["status"], "in_follow_up")

    def test_cohorts_missingness_medians(self):
        a = analyse(self.rows, cohort_records())
        self.assertIn("dex", a["cohorts"])
        self.assertIn("birth_hour_utc", a["cohorts"])
        self.assertEqual(a["missingness"]["overall"]["h1"]["unobservable"], 1)
        self.assertEqual(a["medians_by_status"]["dead"]["n"], 6)
        self.assertEqual(a["collector"]["api_calls_total"], 21)


class TestCollector(unittest.TestCase):
    def item(self, addr="new1", created="2026-12-11T07:57:00Z", reserve="1500"):
        return {"attributes": {"address": addr, "name": "N\u202eEW / SOL",
                               "pool_created_at": created,
                               "base_token_price_usd": "0.001",
                               "reserve_in_usd": reserve, "fdv_usd": "3000",
                               "volume_usd": {"h1": "40"},
                               "transactions": {"h1": {"buys": 2, "sells": 1,
                                                       "unique_traders": 3}}},
                "relationships": {"dex": {"data": {"id": "solana_pump-fun"}},
                                  "base_token": {"data": {"id": "solana_tok"}}}}

    def test_enrollment_age_gate_and_cleaning(self):
        e = enrollment_from_item(self.item(), NOW)
        self.assertEqual(e["dex"], "pump-fun")
        self.assertNotIn("\u202e", e["pool_name"])
        self.assertIsNone(enrollment_from_item(
            self.item(created="2026-12-11T06:00:00Z"), NOW))  # too old

    def test_collect_enrolls_dedupes_and_checks(self):
        with tempfile.TemporaryDirectory() as td:
            log = CohortLog(os.path.join(td, "cohort.jsonl"))
            old = enrollment("old1", born="2026-12-11T06:30:00Z")
            old["enrolled_at_utc"] = "2026-12-11T06:32:00Z"
            log.append(old)
            calls = []

            def fetch(path):
                calls.append(path)
                if "megafilter" in path:
                    return 200, {"data": [self.item(), self.item()]}
                if "ohlcv" in path:
                    start = int((NOW - timedelta(minutes=60)).timestamp())
                    return 200, {"data": {"attributes": {"ohlcv_list":
                                 [[start, 1, 1, 0.3, 0.4, 9]]}}}
                return 200, {"data": {"attributes": {"reserve_in_usd": "1800",
                                                     "base_token_price_usd": "0.4"}}}
            t = Transport(fetch=fetch, min_spacing=0)
            result = collect(log, t, now=NOW)
            self.assertEqual(result["enrolled"], 1)      # dupe in page dropped
            self.assertEqual(result["checks"], 1)        # old1 1h check due
            checks = [r for r in log.records if r["type"] == "check"]
            self.assertEqual(checks[0]["outcome"], "dead")  # low .3 vs P0 1.0
            self.assertTrue(log.verify()[0])
            # Terminal pools never come due again; newborn not due yet.
            self.assertEqual(due_checks(log.records, NOW), [])

    def test_429_stops_immediately_and_is_recorded(self):
        with tempfile.TemporaryDirectory() as td:
            log = CohortLog(os.path.join(td, "cohort.jsonl"))
            t = Transport(fetch=lambda p: (429, "slow down"), min_spacing=0)
            result = collect(log, t, now=NOW)
            self.assertIn("429", result["stopped"])
            self.assertEqual(t.calls, 1)  # no retry loop
            self.assertIn("429", log.records[-1]["stopped"])

    def test_chain_detects_tampering(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "cohort.jsonl")
            log = CohortLog(path)
            log.append(enrollment("a"))
            log.append(check("a", 1, "dead", "price"))
            lines = open(path).read().replace('"dead"', '"alive"')
            open(path, "w").write(lines)
            self.assertFalse(CohortLog(path).verify()[0])


class TestPublishing(unittest.TestCase):
    def test_build_reports_card_downloads(self):
        with tempfile.TemporaryDirectory() as td:
            data = build(cohort_records(), None, td, now=NOW)
            self.assertEqual(data["sample"]["pools"], 10)
            report = open(os.path.join(td, "docs", "reports",
                                       "2026-12-11.md")).read()
            for needle in ("Kaplan–Meier", "Sensitivity", "Missingness",
                           "not the whole Solana market", "CoinGecko"):
                self.assertIn(needle, report)
            self.assertTrue(os.path.exists(os.path.join(
                td, "docs", "reports", "2026-12-11.html")))
            card = open(os.path.join(td, "docs", "cards",
                                     "survival-card.svg")).read()
            self.assertIn("10 newborn pools", card)
            self.assertIn("CoinGecko", card)
            downloads = os.listdir(os.path.join(td, "docs", "downloads"))
            self.assertEqual(len(downloads), 2)
            csv_text = csv_body(pool_rows(cohort_records()))
            self.assertIn("event_interval_start_h", csv_text.splitlines()[0])
            self.assertEqual(len(csv_text.splitlines()), 11)

    def test_card_says_not_due_instead_of_inventing(self):
        rows = pool_rows([enrollment("a")])
        svg = survival_card_svg(rows, analyse(rows, [enrollment("a")]),
                                "2026-12-11T08:00:00Z")
        self.assertIn("not due yet", svg)
        self.assertIn("no extrapolation", svg)


class TestFreshClone(unittest.TestCase):
    def test_keyless_clone_rebuilds_and_verifies(self):
        with tempfile.TemporaryDirectory() as td:
            for name in ("halflife", "data", "docs", "tests"):
                src = os.path.join(ROOT, name)
                if os.path.exists(src):
                    shutil.copytree(src, os.path.join(td, name),
                                    ignore=shutil.ignore_patterns("__pycache__"))
            env = {k: v for k, v in os.environ.items()
                   if "COINGECKO" not in k and "HALF_LIFE" not in k}
            for cmd in (["-m", "halflife", "build"], ["-m", "halflife", "verify"],
                        ["-m", "halflife", "status"]):
                out = subprocess.run([sys.executable] + cmd, cwd=td, env=env,
                                     capture_output=True, text=True)
                self.assertEqual(out.returncode, 0, out.stderr)
            data = json.load(open(os.path.join(td, "docs", "data.json")))
            self.assertGreaterEqual(data["sample"]["pools"], 1)

    def test_no_secrets_or_sibling_branding_in_repo(self):
        banned = ("x-cg-pro-api-key\": \"", "CG-", "receipt", "Brier",
                  "Skeptic", "paper wallet")
        for base, _, files in os.walk(ROOT):
            if "__pycache__" in base or "/.git" in base:
                continue
            for f in files:
                if f.endswith((".py", ".js", ".html", ".md", ".css")) and \
                        "test_" not in f:
                    text = open(os.path.join(base, f), encoding="utf-8",
                                errors="ignore").read()
                    for word in banned:
                        self.assertNotIn(word, text, f"{word} in {f}")


if __name__ == "__main__":
    unittest.main()
