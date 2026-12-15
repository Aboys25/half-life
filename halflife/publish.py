"""Publish: site data, dated reports, embeddable card, labelled downloads.

A pure function of the cohort log, so a keyless fresh clone regenerates the
same analysis. Caveats travel with the artefacts: n, window, censored and
attribution are printed on the card and at the top of every report, so a
screenshot cannot outrun its sample size.
"""

import csv
import html
import io
import json
import os

from . import (ATTRIBUTION, BIAS, EVENT_DEFINITION, SAMPLE_DEFINITION,
               SCHEMA_VERSION)
from .cohort import analyse, kaplan_meier, median_half_life, pool_rows
from .collector import CHECK_AGES_HOURS
from .util import utc_now_iso

CSV_FIELDS = ["pool_address", "pool_name", "dex", "base_token_id",
              "pool_created_at_utc", "enrolled_at_utc", "enrollment_age_minutes",
              "birth_hour_utc", "price_usd", "reserve_usd", "fdv_usd",
              "volume_h1_usd", "buys_h1", "sells_h1", "unique_traders_h1",
              "exit_impact_500_pct", "status", "event_leg",
              "last_known_alive_hours", "geckoterminal_url"]


def _fmt_ts(iso):
    return (iso or "n/a")[:16].replace("T", " ") + " UTC" if iso else "n/a"


def _pct(x):
    return "—" if x is None else f"{x:.1%}"


def data_as_of(records):
    stamps = [r.get("enrolled_at_utc") or r.get("checked_at_utc")
              or r.get("ran_at_utc") for r in records]
    return max([s for s in stamps if s], default=None)


def csv_body(rows):
    fields = list(CSV_FIELDS) + ["event_interval_start_h", "event_interval_end_h"]
    for a in CHECK_AGES_HOURS:
        fields += [f"h{a}_{k}" for k in ("outcome", "leg", "price_drop_pct",
                                         "reserve_drop_pct", "ohlcv_bars",
                                         "checked_at_utc")]
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=fields, lineterminator="\n")
    w.writeheader()
    for r in rows:
        flat = {k: r.get(k) for k in CSV_FIELDS}
        interval = r.get("event_interval_hours") or [None, None]
        flat["event_interval_start_h"], flat["event_interval_end_h"] = interval
        for a in CHECK_AGES_HOURS:
            for k, v in (r["checks"].get(f"h{a}") or {}).items():
                if f"h{a}_{k}" in fields:
                    flat[f"h{a}_{k}"] = v
        w.writerow(flat)
    return buf.getvalue()


def _curve_lines(points):
    out = []
    for p in points:
        if p["survival"] is None:
            out.append(f"- {p['age_hours']}h: no resolved risk set yet "
                       f"({p['unobservable']} unobservable, "
                       f"{p['not_yet_due_or_unchecked']} not yet due/unchecked) "
                       f"— no number invented")
        else:
            ci = p["survival_ci95"]
            out.append(f"- {p['age_hours']}h: survival {_pct(p['survival'])} "
                       f"(95% CI {_pct(ci[0])}–{_pct(ci[1])}), at risk "
                       f"{p['at_risk']}, deaths {p['deaths']}, "
                       f"migrated/withdrawn {p['migrated_or_withdrawn']}, "
                       f"unobservable {p['unobservable']}, hazard "
                       f"{_pct(p['hazard'])}"
                       + ("  ⚠ small risk set" if p["small_risk_set"] else ""))
    return out


def report_markdown(day, day_rows, rows, analysis, as_of):
    day_curve = kaplan_meier(day_rows)
    hl, day_hl = analysis["median_half_life"], median_half_life(day_curve)
    lines = [
        f"# Half-Life daily report — pools born {day}", "",
        f"**{len(day_rows)} pools enrolled from that UTC day's births; "
        f"cumulative cohort {len(rows)} pools, data as of {_fmt_ts(as_of)}.** "
        f"Our logged birth cohort only, not the whole Solana market. "
        f"Outcomes mature after the birth day; this file is regenerated from "
        f"the cohort log on every build, so a young day's 24h line fills in "
        f"rather than being hand-edited around the results.", "",
        f"Definitions (locked before collection, PROTOCOL.md): "
        f"{EVENT_DEFINITION}", "",
        f"Sample: {SAMPLE_DEFINITION}", "",
        "## This day's births — Kaplan–Meier (migration censored)", "",
    ]
    lines += _curve_lines(day_curve)
    lines += ["", f"Median half-life, this day: "
              + (f"**≈{day_hl['hours']}h** — {day_hl['status']}."
                 if day_hl["hours"] else f"not quoted — {day_hl['status']}."),
              "", "## Cumulative cohort — Kaplan–Meier (migration censored)", ""]
    lines += _curve_lines(analysis["curve"])
    lines += ["", "## Sensitivity — migration counted as death", "",
              "The gap between this curve and the primary one is the size of "
              "the migration uncertainty. Both, always.", ""]
    lines += _curve_lines(analysis["curve_migration_as_death"])
    lines += ["", f"Median half-life, cumulative: "
              + (f"**≈{hl['hours']}h** — {hl['status']}." if hl["hours"]
                 else f"not quoted — {hl['status']}."),
              "", f"Statuses: {analysis['statuses']}.",
              "", "## Missingness (unobservable share of checks, by starting reserve)", ""]
    for row in analysis["missingness"]["by_starting_reserve"]:
        lines.append(f"- {row['bucket']}: " + "; ".join(
            f"{a}h {row[f'h{a}']['unobservable']}/{row[f'h{a}']['checked']} "
            f"({_pct(row[f'h{a}']['share'])})" for a in CHECK_AGES_HOURS))
    for cohort in analysis["cohorts"].values():
        lines += ["", f"## Cohort — {cohort['label']}", ""]
        for r in cohort["rows"]:
            cells = "; ".join(
                f"{p['age_hours']}h " + ("—" if p["survival"] is None else
                f"{_pct(p['survival'])} (risk {p['at_risk']})")
                for p in r["curve"])
            lines.append(f"- **{r['bucket']}** ({r['pools']} pools): {cells}")
    c = analysis["collector"]
    lines += ["", "## Collection integrity (derived from the log)", "",
              f"- {c['polls']} polls, {_fmt_ts(c['first_poll_utc'])} → "
              f"{_fmt_ts(c['last_poll_utc'])}; {c['api_calls_total']} recorded "
              f"CoinGecko calls ({c['api_calls_note']}).",
              "- Gaps over 60 minutes (cadence is 30; cohorts born inside a "
              "gap are permanently missing, never backfilled): "
              + ("; ".join(f"{_fmt_ts(g['after_utc'])} → {_fmt_ts(g['until_utc'])} "
                           f"({g['minutes']} min)"
                           for g in c["collection_gaps_over_60min"])
                 or "none in this snapshot") + ".",
              "- Polls that collected data but left no run record: "
              + (", ".join(_fmt_ts(t) for t in c["polls_missing_run_record"])
                 or "none") + ".",
              f"- Due-check backlog after the last recorded poll: "
              f"{c['due_backlog_after_last_poll']}."]
    lines += ["", "## Bias and limitations, every time", ""]
    lines += [f"- {b}" for b in BIAS]
    lines += ["", f"{ATTRIBUTION}. Not financial advice. Generated by "
              "`python3 -m halflife build` from `data/cohort.jsonl`.", ""]
    return "\n".join(lines)


def _md_to_html(md, title):
    """Deliberately tiny renderer for our own generated Markdown only."""
    out, in_list = [], False
    for line in md.splitlines():
        text = html.escape(line)
        while "**" in text:
            text = text.replace("**", "<strong>", 1).replace("**", "</strong>", 1) \
                if text.count("**") >= 2 else text.replace("**", "", 1)
        text = text.replace("`", "")
        if line.startswith("- "):
            if not in_list:
                out.append("<ul>"); in_list = True
            out.append(f"<li>{text[2:]}</li>"); continue
        if in_list:
            out.append("</ul>"); in_list = False
        if line.startswith("## "):
            out.append(f"<h2>{text[3:]}</h2>")
        elif line.startswith("# "):
            out.append(f"<h1>{text[2:]}</h1>")
        elif line.strip():
            out.append(f"<p>{text}</p>")
    if in_list:
        out.append("</ul>")
    return ("<!doctype html><html lang=\"en\"><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            f"<title>{html.escape(title)}</title><style>"
            "body{background:#0b1114;color:#d8e2e4;font:16px/1.6 Georgia,serif;"
            "max-width:780px;margin:0 auto;padding:40px 22px}h1,h2{font-family:"
            "ui-monospace,Menlo,monospace;color:#5eead4}h1{font-size:26px}"
            "h2{font-size:17px;margin-top:34px}strong{color:#fbbf24}"
            "li{margin:6px 0}a{color:#5eead4}</style>"
            + "\n".join(out) + "</html>\n")


def survival_card_svg(rows, analysis, as_of):
    ages = [0] + list(CHECK_AGES_HOURS)
    xs = {a: 110 + i * 145 for i, a in enumerate(ages)}
    def y(rate): return 460 - rate * 270
    def path(points):
        pts = [(0, 1.0)] + [(p["age_hours"], p["survival"]) for p in points
                            if p["survival"] is not None]
        # Step curve: discrete checks are steps, not a smooth promise.
        d, prev = f"M{xs[0]},{y(1.0):.0f}", 1.0
        for t, s in pts[1:]:
            d += f" L{xs[t]},{y(prev):.0f} L{xs[t]},{y(s):.0f}"
            prev = s
        return d
    labels = []
    for p in analysis["curve"]:
        x, a = xs[p["age_hours"]], p["age_hours"]
        if p["survival"] is not None:
            labels.append(
                f'<text x="{x}" y="502" text-anchor="middle" font-size="22" fill="#d8e2e4">{a}h · {_pct(p["survival"])}</text>'
                f'<text x="{x}" y="530" text-anchor="middle" font-size="16" fill="#8fa3a8">risk {p["at_risk"]} · †{p["deaths"]}</text>')
        else:
            labels.append(f'<text x="{x}" y="502" text-anchor="middle" font-size="22" fill="#5b6b70">{a}h · —</text>'
                          f'<text x="{x}" y="530" text-anchor="middle" font-size="16" fill="#5b6b70">not due yet</text>')
    hl = analysis["median_half_life"]
    headline = (f"Median half-life ≈ {hl['hours']}h (interval {hl['interval_hours']}h)"
                if hl["hours"] else "Half-life not crossed yet — no extrapolation")
    censored = sum(v for k, v in analysis["statuses"].items()
                   if k in ("migrated_or_withdrawn", "censored_unobservable"))
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="630" viewBox="0 0 1200 630" font-family="ui-monospace,Menlo,monospace">
<rect width="1200" height="630" fill="#0b1114"/>
<text x="64" y="70" font-size="20" letter-spacing="6" fill="#5eead4">HALF-LIFE · A BIRTH COHORT OF SOLANA POOLS</text>
<text x="64" y="120" font-size="39" font-weight="bold" fill="#eef6f6">How long do new pools actually live?</text>
<text x="64" y="156" font-size="21" fill="#fbbf24">{html.escape(headline)}</text>
<line x1="80" y1="{y(0.5):.0f}" x2="1010" y2="{y(0.5):.0f}" stroke="#33454b" stroke-dasharray="6 6"/>
<text x="1022" y="{y(0.5)+6:.0f}" font-size="18" fill="#8fa3a8">50%</text>
<line x1="80" y1="460" x2="1010" y2="460" stroke="#33454b"/>
<path d="{path(analysis['curve_migration_as_death'])}" fill="none" stroke="#f87171" stroke-width="3" stroke-dasharray="7 6"/>
<path d="{path(analysis['curve'])}" fill="none" stroke="#5eead4" stroke-width="4"/>
<text x="760" y="200" font-size="17" fill="#5eead4">— migration censored</text>
<text x="760" y="228" font-size="17" fill="#f87171">- - migration = death</text>
{''.join(labels)}
<text x="64" y="588" font-size="19" fill="#8fa3a8">{len(rows)} newborn pools enrolled · {censored} censored/migrated · our cohort, not the market · {_fmt_ts(as_of)} · {ATTRIBUTION}</text>
</svg>
'''


def build(records, pilot, root, now=None):
    docs = os.path.join(root, "docs")
    for sub in ("reports", "cards", "downloads"):
        os.makedirs(os.path.join(docs, sub), exist_ok=True)
    rows = pool_rows(records)
    analysis = analyse(rows, records)
    as_of = data_as_of(records)
    stamp = (as_of or "unknown")[:16].replace(":", "").replace("-", "") \
        .replace("T", "-") + "Z"
    for name in os.listdir(os.path.join(docs, "downloads")):
        os.remove(os.path.join(docs, "downloads", name))
    csv_name, json_name = (f"half-life-cohort-{stamp}.csv",
                           f"half-life-cohort-{stamp}.json")
    with open(os.path.join(docs, "downloads", csv_name), "w", encoding="utf-8") as fh:
        fh.write(csv_body(rows))
    with open(os.path.join(docs, "downloads", json_name), "w", encoding="utf-8") as fh:
        json.dump({"schema": SCHEMA_VERSION, "data_as_of_utc": as_of,
                   "protocol": "PROTOCOL.md (locked before collection)",
                   "event_definition": EVENT_DEFINITION,
                   "sample_definition": SAMPLE_DEFINITION,
                   "attribution": ATTRIBUTION, "pools": rows},
                  fh, indent=1, ensure_ascii=False)
    reports = []
    for day in sorted({r["pool_created_at_utc"][:10] for r in rows}):
        day_rows = [r for r in rows if r["pool_created_at_utc"][:10] == day]
        md = report_markdown(day, day_rows, rows, analysis, as_of)
        for ext, body in (("md", md), ("html", _md_to_html(
                md, f"Half-Life daily report {day}"))):
            with open(os.path.join(docs, "reports", f"{day}.{ext}"), "w",
                      encoding="utf-8") as fh:
                fh.write(body)
        reports.append({"date": day, "markdown": f"reports/{day}.md",
                        "html": f"reports/{day}.html", "pools": len(day_rows)})
    with open(os.path.join(docs, "cards", "survival-card.svg"), "w",
              encoding="utf-8") as fh:
        fh.write(survival_card_svg(rows, analysis, as_of))
    data = {
        "title": "Half-Life — how long new Solana pools actually live",
        "generated_at_utc": utc_now_iso(now), "data_as_of_utc": as_of,
        "attribution": ATTRIBUTION, "event_definition": EVENT_DEFINITION,
        "sample": {"pools": len(rows),
                   "first_birth_utc": rows[0]["pool_created_at_utc"] if rows else None,
                   "last_birth_utc": rows[-1]["pool_created_at_utc"] if rows else None,
                   "definition": SAMPLE_DEFINITION, "bias": BIAS,
                   "check_ages_hours": list(CHECK_AGES_HOURS)},
        "downloads": {"csv": f"downloads/{csv_name}",
                      "json": f"downloads/{json_name}",
                      "label": f"Per-pool cohort dataset, data as of {_fmt_ts(as_of)}"},
        "reports": reports, "card": "cards/survival-card.svg",
        "pilot": pilot, **analysis,
        "pools": [{k: r.get(k) for k in (
            "pool_name", "pool_address", "dex", "pool_created_at_utc",
            "enrollment_age_minutes", "reserve_usd", "exit_impact_500_pct",
            "status", "event_interval_hours", "event_leg",
            "last_known_alive_hours", "geckoterminal_url")} | {"checks": {
                a: {k: c.get(k) for k in ("outcome", "price_drop_pct",
                                          "reserve_drop_pct", "ohlcv_bars")}
                for a, c in r["checks"].items()}} for r in rows],
    }
    with open(os.path.join(docs, "data.json"), "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1, ensure_ascii=False)
    return data
