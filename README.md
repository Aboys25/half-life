# Half-Life — how long new Solana pools actually live

**A prospective birth-cohort survival study of newborn Solana pools: enrolled
minutes after creation, checked at 1/3/6/12/24/72 hours, with the denominator,
the censored, and the open dataset published.**

"How long does a long-tail pool live?" is a question crypto media asks weekly
and usually answers with vibes or a survivor's screenshot. The reason is
structural: the lists everyone looks at — trending, top volume, gainers — only
contain pools that already survived. Study survival from a trending page and
you have baked the answer in before the first query.

Half-Life starts at the other end. On a 30-minute schedule it enrolls Solana pools
that were created minutes earlier, through CoinGecko's onchain megafilter with
**no quality filter**, and then follows each one on a fixed schedule until it
dies, migrates, becomes unmeasurable, or the study window ends. Nobody knows
which when they are enrolled. That is the whole trick, and it is the thing a
backtest on survivors can never retrofit.

![Half-Life survival card: curve, n, censored, window, attribution](docs/cards/survival-card.svg)

Live demo: <https://aboys25.github.io/half-life/> · Repo: <https://github.com/Aboys25/half-life>

> ## ⚠ Disclosure — this project failed its own checkpoint, and is submitted as-is
>
> PROTOCOL.md (locked 2026-12-11, before collection) pre-committed a checkpoint for
> 13 Dec 2026: collector continuous ≥24 hours, healthy resolved 24h checks, dated
> report + dataset, sibling project not delayed — fail any one and Half-Life would
> not be submitted. **That checkpoint was not met.** The collector VM was lost and
> with it the original 11–12 Dec cohort; those pools are **not** in this dataset and
> were not backfilled or reconstructed. The published snapshot is the fresh log
> restarted 13 Dec 2026 (first births 2026-12-13T09:13:50Z), frozen
> 2026-12-15T06:21:01Z: 1,558 pools enrolled, 288 dead, 143 migrated/withdrawn,
> 589 censored unobservable (37.8% of the cohort), 538 still in follow-up.
> Collection after the restart was imperfect: a due-check backlog of 880 after the
> last recorded poll, repeated transport failures / call-cap stops recorded in the
> log, and 6 polls that collected data but left no run record. No backfill, no
> imputation, no extrapolated median half-life (survival had not crossed 50% by
> 24h). On 15 Dec 2026 the builder decided to submit this snapshot as-is with this
> disclosure attached, rather than quietly bury a failed checkpoint. Judge it on
> those terms; every number below is generated from the frozen log.

## Results in this snapshot

<!-- NUMBERS:START -->
**Snapshot 2026-12-15T06:21:01.946733Z** — 1558 newborn pools enrolled, births 2026-12-13T09:13:50Z → 2026-12-15T03:51:05Z, median age at enrollment 0.66 minutes (n=1558), 97 collector polls, 7164 recorded CoinGecko calls (recorded calls (run records only); polls listed in polls_missing_run_record made additional calls the log cannot count). Statuses: censored_unobservable 589, dead 288, in_follow_up 538, migrated_or_withdrawn 143.

Collection gaps over 60 minutes, derived from the log: none. Cohorts born inside a gap are permanently missing — not backfilled, not imputed. Polls that collected data but left no run record: 2026-12-13T19:50Z, 2026-12-13T23:51Z, 2026-12-14T18:20Z, 2026-12-14T20:21Z, 2026-12-14T21:21Z, 2026-12-14T23:21Z. Due-check backlog after the last recorded poll: 880.

Kaplan–Meier, primary curve (migration censored):

| Age | At risk | Dead | Migrated/withdrawn | Unobservable | Not yet due/unchecked | Hazard | Survival (95% CI) |
|---|---|---|---|---|---|---|---|
| 1h | 870 | 279 | 140 | 408 | 280 | 32.1% | 67.9% (64.8%–71.0%) |
| 3h | 284 | 4 | 1 | 161 | 6 | 1.4% | 67.0% (63.8%–70.2%) |
| 6h | 258 | 4 | 1 | 0 | 25 | 1.6% | 65.9% (62.6%–69.2%) |
| 12h | 158 | 1 | 0 | 43 | 57 | 0.6% | 65.5% (62.1%–68.9%) |
| 24h | 74 | 0 | 0 | 0 | 92 | 0.0% | 65.5% (62.1%–68.9%) |
| 72h | 0 | 0 | 0 | 0 | 78 | — | no resolved risk set yet |

Sensitivity curve (migration counted as death; its Dead column therefore includes the Migrated/withdrawn column):

| Age | At risk | Dead | Migrated/withdrawn | Unobservable | Not yet due/unchecked | Hazard | Survival (95% CI) |
|---|---|---|---|---|---|---|---|
| 1h | 870 | 419 | 140 | 408 | 280 | 48.2% | 51.8% (48.5%–55.2%) |
| 3h | 284 | 5 | 1 | 161 | 6 | 1.8% | 50.9% (47.6%–54.3%) |
| 6h | 258 | 5 | 1 | 0 | 25 | 1.9% | 49.9% (46.5%–53.3%) |
| 12h | 158 | 1 | 0 | 43 | 57 | 0.6% | 49.6% (46.2%–53.1%) |
| 24h | 74 | 0 | 0 | 0 | 92 | 0.0% | 49.6% (46.2%–53.1%) |
| 72h | 0 | 0 | 0 | 0 | 78 | — | no resolved risk set yet |

Median half-life: not quoted — not crossed by the last measured age (24h survival 65.5%); we do not extrapolate.

Unobservable share of checks, by starting reserve: <$1k 1h 67/163, 3h 77/83, 6h 62/68, 12h 52/56, 24h 19/19; $1–2.5k 1h 292/770, 3h 418/643, 6h 377/587, 12h 343/475, 24h 130/197; $2.5–10k 1h 49/185, 3h 66/107, 6h 61/96, 12h 53/80, 24h 17/26; >$10k 1h 0/160, 3h 3/19, 6h 3/16, 12h 5/9, 24h 3/5.

Daily reports in this snapshot: 2026-12-13 (658 births), 2026-12-14 (780 births), 2026-12-15 (120 births). Dataset: `docs/downloads/half-life-cohort-20261215-0621Z.csv` + `docs/downloads/half-life-cohort-20261215-0621Z.json`.
<!-- NUMBERS:END -->

Read that table the way it was designed to be read: survival is a rate
*among the measurable*, above a $500 reserve floor, on page 1 of a
newest-first list, at a 30-minute cadence, in one market regime. The
unobservable column is not a footnote — in this snapshot 589 of 1,558 pools
(37.8%) ended censored unobservable, part market silence,
part a measurement wart locked in with the protocol (below). The distance
between the two curves is the migration uncertainty, in public, instead of
a definition quietly chosen to flatter a headline. If the median half-life
line says "not quoted", that is the result: measured survival had not
crossed 50% by the last measured age, and we do not extrapolate a study
that is days old into a law.

## The protocol came first

[`PROTOCOL.md`](PROTOCOL.md) was locked at **2026-12-11T07:26Z, before the
first cohort call** — sample, outcomes, analysis outline, call budget, and a
pre-committed "what would make us not publish" checkpoint. The original cohort log started after it; that log was lost with the
collector VM (see disclosure above), and the log in this repo is the fresh
restart from 13 Dec 2026 under the same locked definitions. Definitions do not move
after results arrive; warts get published next to the numbers.

- **Sample, exactly one list:** `GET /api/v3/onchain/pools/megafilter`,
  `networks=solana`, `pool_created_hour_max=1`, `reserve_in_usd_min=500`,
  `sort=pool_created_at_desc`, page 1. Eligible only if created ≤30 minutes
  before the poll; ≤20 per poll; never re-enrolled. No GT Score, no volume
  floor, no `no_honeypot` (unsupported for Solana). **Trending is excluded on
  purpose** — it is poison for a survival study.
- **Follow-up:** checks at ages **1, 3, 6, 12, 24, 72 hours from birth**, two
  calls each (cumulative minute OHLCV pinned to the due instant + pool detail
  for reserve), oldest due first, hard per-run call cap, HTTP 429 stops the run.
- **Dead** = OHLCV low since enrollment ≤50% of enrollment price, **or**
  reserve at check ≤50% of enrollment with the price low also down ≥25%.
- **Migrated / withdrawn** = reserve halved *without* that price distress. The
  shape a bonding-curve-to-DEX migration or a quiet liquidity pull leaves; pool
  data cannot prove which, so it is its own competing outcome — **censored in
  the primary curve, death in the sensitivity curve printed beside it**. The
  gap between the curves is the size of the uncertainty.
- **Unobservable** = no OHLCV bars and no reserve halving. Never alive. In the
  pilot, every unresolvable pool sat in the thinnest reserve bucket: the pools
  likeliest to die are also the likeliest to be too quiet to measure, so
  missingness gets its own table by cohort.
- **Interval-censored, honestly:** fixed check ages mean we know the interval
  a pool died in, not the minute. A median half-life is quoted only if measured
  survival actually crosses 50%, as a labelled interpolation. "Not crossed
  yet" is a publishable answer.

## What you get

- **Kaplan–Meier survival curve** (discrete-time product limit over the check
  ages, Greenwood 95% CIs) with the full accounting at every age: at risk,
  deaths, migrated, unobservable, not yet due, hazard. Plus the
  migration-as-death sensitivity curve, always.
- **Cohort explorer:** starting reserve, DEX/venue, hour of birth, estimated
  $500 exit impact, enrollment age — survival with CIs and risk sets, small
  risk sets flagged, confounding stated.
- **Dated daily reports** (`docs/reports/`, Markdown + HTML): "pools born that
  day: how many are still alive at 1/3/6/12/24/72 hours", regenerated from the
  log on every build so young days fill in instead of being hand-edited.
- **Open dataset** (`docs/downloads/`, CSV + JSON, snapshot-labelled): one row
  per pool — born, enrolled, starting reserve, DEX, every check, outcome,
  interval, which leg fired — plus the append-only hash-chained log it derives
  from and a [data dictionary](DATA-DICTIONARY.md). Recompute it, or refute it.
- **Embeddable SVG card** carrying n, censored, window and
  CoinGecko/GeckoTerminal attribution on the card itself, so a screenshot
  can't outrun its sample size.
- **A static site** (`docs/`, GitHub Pages, zero CDN/webfonts) that renders the
  labelled snapshot and would rather show an error panel than invent a chart.

## Run it (keyless)

```bash
python3 -m halflife build     # site, reports, card, downloads from data/cohort.jsonl
python3 -m halflife verify    # hash chain + published curve re-derivation
python3 -m halflife status    # headline numbers with their risk sets
python3 -m unittest discover -s tests
python3 -m http.server -d docs 8000
```

Python 3.10+ standard library only. A fresh clone rebuilds every published
number with no API key and no other folder. To run your own cohort, set your
own `COINGECKO_API_KEY` (or a `HALF_LIFE_TRANSPORT_CMD`; all variables, key left blank, in [`.env.example`](.env.example)) and schedule
`python3 -m halflife collect` every 30 minutes; the collector is
`halflife/collector.py`, the budget rules are in PROTOCOL.md.

## How the CoinGecko API is used

| Endpoint | Why |
|---|---|
| `GET /api/v3/onchain/pools/megafilter` (`networks=solana`, `pool_created_hour_max=1`, `reserve_in_usd_min=500`, `sort=pool_created_at_desc`, `page=1`, `include=base_token,quote_token,dex`) | The only enrollment list, and the reason this study is possible: newborn pools, newest first, **before** anyone knows whether they live, with DEX and token identity included. No quality filter, deliberately. |
| `GET /api/v3/onchain/networks/solana/pools/{address}/ohlcv/minute` (`aggregate` 1/5/15 by horizon, `currency=usd`, `before_timestamp` pinned to the due instant) | The cumulative price path for each check. Pinning the window means a late check reads the same bars a prompt one would have; bars starting before enrollment are dropped. |
| `GET /api/v3/onchain/networks/solana/pools/{address}` | Reserve and price at check time — the reserve leg, with its check-time-only limitation stated wherever it is used. |

Data: CoinGecko / GeckoTerminal. Collection uses a complimentary hackathon
participant key (access to 31 Dec 2026); the published product is keyless and
snapshot-based. Per-run call cap 130, internal spacing fence, 429 is a hard
stop recorded in the log — As check ages accumulate a poll can reach the cap; when it does, the oldest
due checks go first, the backlog is recorded in the log and printed with
the data, and a late check still reads its pinned OHLCV window (its reserve
leg is reserve at the later check time — stated, not hidden). Recorded
calls are the sum of run records; a poll that crashed before writing one
is listed by timestamp instead of being silently absorbed.

## How Solana is used

The cohort is Solana's newborn pools and nothing else. Enrollment is the
CoinGecko onchain megafilter pinned to `networks=solana`, pools created
within the last hour, newest first, no quality filter; follow-up reads each
enrolled Solana pool's OHLCV and reserve at fixed ages. Every published row
carries the Solana pool address, its DEX, its birth instant and a
GeckoTerminal link, so a reader can inspect the onchain pool behind any
death, migration or unobservable check. The question only makes sense at
Solana's birth rate: thousands of pools a day, most of them thin, almost
none of them followed from birth with the denominator kept. Read-only
throughout — no wallet, no signing, no transactions.

## The pilot (labelled pilot, not cohort data)

Earlier on 11 Dec, a mixed-age pilot through the team's shared collection
pipeline (140 observations, 126 pools, about 100 minutes of intake, snapshot
2026-12-11T07:00:53Z; aggregate quoted here only; pilot rows and any pilot summary file are deliberately
not in this repo, and the published snapshot's `pilot` field is null) found **26 of n=55 resolved pools collapsed within one hour
(47.3%)**, 25 more unresolvable — every one in the thinnest reserve bucket —
and 8 of the 26 deaths reserve-only, the migration shape. That sample included
trending/new lists and older slices: exactly the design flaws the birth cohort
was built to remove. Pilot numbers are never pooled into cohort numbers.

## What is shared, and what is not

Disclosure, brightly: **same team, same CoinGecko key and transport
infrastructure, and a sibling project (Nope, an AI-agents entry) exists.**
Everything that makes this a study is separate and was built for it: the
research question, the birth-cohort sample design (newborns only, $500 floor,
no trending, no older slices, enrollment minutes after birth), its own
collector process, lock and hash-chained log, definitions locked in its own
protocol (migration as a competing outcome, not a collapse), time-to-event
analysis with censoring, daily reports, open per-pool dataset, site, and this
repo. The cohort's first 20 pools had zero overlap with the sibling's pools;
overlap can occur by chance when both observe the same market, and no row is
copied in either direction. One project, one track, said out loud because it
is true.

## Bias and limitations, before you quote us

- The **$500 floor** excludes the thinnest births — plausibly the deadliest.
  Every rate is a rate above that floor, on page 1, at a 30-minute cadence.
- **Cadence samples time:** newest-first page 1 every 30 minutes takes the most
  recent births of each half hour; busy minutes are under-sampled.
- **Reference values are at enrollment**, minutes after birth. A pool that
  already halved before enrollment starts from enrollment values; that bias
  overstates survival.
- **Reserve is check-time only.** Liquidity that vanished and returned between
  checks is invisible to the reserve leg.
- **Migration cannot be proven** from pool data alone — hence two curves.
- **Unobservable is not random** — hence the missingness table, and censored
  pools are never survivors.
- **Days of one market regime**, not years; 72h exists only for the earliest
  births. A running instrument that gets more honest as n grows, not a law.
- **A measurement wart, published instead of patched mid-study:** later
  checks use coarser OHLCV bars (5/15 minutes, per the locked protocol) and
  bars starting before enrollment are dropped, so a pool whose only trades
  happened in its first minutes can be measured alive at 1h and unobservable
  at 3h. Part of the rising unobservable share at later ages is that
  artifact, not market silence. Changing the bar rule after seeing results
  is exactly what the locked protocol forbids; the wart is the price, and it
  is printed next to every curve it touches.
- **Collection gaps, backlog and stops are real and listed from the log.**
  The original 11–12 Dec cohort was lost with the collector VM and is absent
  entirely (disclosure at the top). In the restarted 13–15 Dec log published
  here there are no poll gaps over 60 minutes, but there is a due-check
  backlog of 880 after the last recorded poll, repeated transport-failure and
  per-run call-cap stops, and 6 polls with no run record — all derived from
  the log and printed with the data. Cohorts born inside any gap are
  permanently missing: not backfilled, not imputed, and no "every 30 minutes"
  claim is made across a gap. `scripts/audit.py` re-derives gaps, lags and the
  checkpoint gate from the log alone.
- **Survival among the measurable.** Unobservable pools leave the risk set
  for the interval they are missing from; if the unmeasurable die at a
  different rate — and the pilot says they cluster in the thinnest reserve
  bucket — the curve is biased in a direction the missingness table bounds
  but cannot remove.
- Small risk sets are flagged ⚠, n=0 is printed as n=0, and the curve stops
  where its data stops.

## Layout

```
PROTOCOL.md            locked before collection: sample, outcomes, checkpoint
DATA-DICTIONARY.md     every dataset field, defined
halflife/collector.py  enrollment + follow-up, hash-chained log, 429 hard stop
halflife/cohort.py     per-pool rows, Kaplan-Meier, censoring, cohorts, missingness
halflife/publish.py    site data, daily reports, SVG card, labelled downloads
data/cohort.jsonl      append-only cohort log (the study itself)
docs/                  static site (index.html + app.js) + reports + cards + downloads (GitHub Pages)
LICENSE                MIT
.env.example           collector variables only, key blank; build/verify are keyless
tests/                 protocol outcomes, KM, collector, publishing, fresh clone
scripts/refresh.sh     one-command finalisation refresh
scripts/audit.py       read-only log audit + checkpoint gate, no API calls
scripts/final_numbers.py  every publishable number, generated, never typed
```

MIT licensed. Not financial advice. Data: CoinGecko / GeckoTerminal.
