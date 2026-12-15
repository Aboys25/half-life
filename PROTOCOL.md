# Half-Life study protocol — locked before collection

**Locked 2026-12-11T07:26Z, before the first cohort call was made.** The
definitions below were written before any cohort outcome existed and are not
moved after seeing results. If a definition turns out to have a wart, the
wart is published next to the numbers (and, where stated, a sensitivity
curve is published beside the primary one). The hash-chained cohort log in
`data/cohort.jsonl` starts after this file; check the timestamps.

A small pilot through the team's shared CoinGecko pipeline earlier the same
day motivated the study and informed the *design choices* (unresolvable
pools cluster in the thinnest cohorts; reserve-only "deaths" are common
enough to need their own category). Pilot rows are **not** cohort rows and
are never pooled into cohort numbers; the pilot is labelled pilot wherever
it is mentioned.

## Question

How long does a newborn Solana long-tail pool live, and what distinguishes
the ones that last? A prospective birth cohort, not a backtest on survivors
and not a dashboard of whatever is trending.

## Sample (birth cohort)

- **Source, exactly one list:** CoinGecko onchain
  `GET /api/v3/onchain/pools/megafilter` with `networks=solana`,
  `pool_created_hour_max=1`, `reserve_in_usd_min=500`,
  `sort=pool_created_at_desc`, `page=1`,
  `include=base_token,quote_token,dex`. No quality filter, no GT Score, no
  volume floor, no `no_honeypot` (unsupported for Solana). A pre-screened
  sample would poison every survival number downstream.
- **Trending is excluded on purpose.** A trending list is poison for a
  survival study: it is, by construction, pools that already survived and
  got busy. Nothing enters this cohort for being popular.
- **Cadence:** one enrollment poll every 30 minutes. Pools are eligible only
  if `pool_created_at` is at most 30 minutes before the poll, price and
  reserve are positive, and the address has never been enrolled. At most 20
  enrollments per poll (page 1). Enrollment age is recorded per pool, so
  "as close to birth as the data allows" is a measurable claim, not a slogan.
- **The $500 floor is a disclosed cut, not a hidden one.** Pools born under
  $500 of reserve — plausibly the deadliest births — are out. Every rate is
  a rate *above that floor, on page 1, at a 30-minute cadence*. The cadence
  samples time, not every birth: busy minutes are under-sampled relative to
  quiet ones, and the newest-first page means each poll takes the most
  recent births, not a random draw of the half hour.
- **Reference values** are the price and reserve at enrollment (minutes
  after birth, recorded), not at the first trade. A pool that already halved
  between birth and enrollment is enrolled at its enrollment values; that
  bias runs toward *overstating* survival and is stated wherever the curve
  is shown.

## Follow-up

Each enrolled pool is checked at ages **1, 3, 6, 12, 24 and 72 hours from
`pool_created_at`** (not from enrollment), on the same 30-minute schedule,
oldest due first, until a terminal outcome or the study window ends.
A check is two calls:

1. `GET /api/v3/onchain/networks/solana/pools/{address}/ohlcv/minute`
   (aggregate 1/5/15 minutes by horizon, `currency=usd`,
   `before_timestamp` pinned to the due instant, so a late check reads the
   same window a prompt one would have). Bars starting before enrollment
   are dropped: their lows may predate the reference price.
2. `GET /api/v3/onchain/networks/solana/pools/{address}` for reserve and
   price at check time. Reserve is therefore observable only at check
   times; liquidity that vanished and returned between checks is invisible
   to the reserve leg. Stated, not hidden.

Checks stop at a terminal outcome (dead or migrated/withdrawn). An
unobservable check does **not** stop follow-up: the OHLCV window is
cumulative from enrollment, so a later check can still resolve the pool.

## Outcomes (locked)

At each check, against enrollment price `P0` and reserve `R0`:

- **Dead** — the minute-OHLCV low since enrollment fell to ≤ 50% of `P0`
  (price death), **or** reserve at check time is ≤ 50% of `R0` *and* the
  OHLCV low also fell at least 25% from `P0` (liquidity death with price
  distress corroborating it).
- **Migrated / withdrawn** (competing outcome, censored in the primary
  curve) — reserve at check time is ≤ 50% of `R0` but the price path never
  fell 25% from `P0`, or no price path was observed while reserve halved.
  This is the shape a bonding-curve-to-DEX migration or a quiet liquidity
  pull leaves; the dataset cannot prove which, so it names the shape and
  refuses to call it either death or survival. A **sensitivity curve**
  counting these as deaths is published beside the primary curve, always.
- **Alive** — a price path was observed and neither rule fired.
- **Unobservable** — no OHLCV bars in the window and no reserve halving, or
  the pool detail is gone. Never counted as alive. In the pilot, every
  unresolvable pool sat in the thinnest reserve bucket: the pools likeliest
  to die are also the likeliest to be too quiet to measure, so missingness
  gets its own table, by cohort.
- **Censored** — migrated/withdrawn (primary curve), still unobservable at
  the last due check, or simply not old enough yet when the snapshot was
  taken. Censoring time is the last check at which the pool was known alive
  (0 if never).

Death is **interval-censored**: pools are checked at fixed ages, so we know
the interval a pool died in — (last known alive, first known dead] — not the
minute. No continuous-time claim is made anywhere.

## Analysis (locked in outline)

- **Discrete-time Kaplan–Meier** over the check ages: at each age, the risk
  set is pools known alive at the previous age and actually resolved
  (alive/dead/migrated) at this one; hazard = deaths / risk set; survival
  is the product limit. Risk set, deaths, migrations, unobservable and
  not-yet-due are printed at every age. Greenwood standard errors.
- **Median half-life** is quoted only if measured survival actually crosses
  50% between two measured ages, as a labelled interpolation with the
  interval beside it. Never extrapolated past the last check; "not crossed
  yet" is a publishable answer.
- **Cohorts:** starting reserve, DEX/venue, hour of birth (UTC), enrollment
  age, estimated $500 exit impact. Small risk sets are flagged, not hidden.
- **Open dataset:** one row per pool (born, enrolled, starting reserve, DEX,
  every check, outcome, interval, which leg fired) as CSV + JSON, labelled
  with the snapshot time, plus the append-only hash-chained log it derives
  from. Recompute everything, or refute it.

## Call budget and politeness

One shared CoinGecko key serves the team's projects; Half-Life's collector
is a separate process with its own lock, its own log and a hard per-run call
cap, scheduled so it does not starve anything else. Internal fence well
under the plan limit; **HTTP 429 stops the run immediately** and is recorded,
never retried in a loop. No key in this repo, in logs, or in URLs: the
collector takes a transport command or the reader's own key from the
environment, and a fresh clone rebuilds every published number from the
committed dataset with no key at all.

## What would make us not publish

Pre-committed checkpoint, 13 Dec 2026 20:00 WIB: the collector must have run
continuously ≥ 24 hours (timestamps in the log, not a claim), the first 24h
checks must have resolved outcomes (n > 0, healthily two digits), at least
one dated daily report + per-pool dataset must generate from real cohort
data with censored/unobservable shown, and the team's first-priority project
must not have been delayed by this one. Fail any one and Half-Life is not
submitted; the data keeps running as research and that is reported plainly.

*Data: CoinGecko / GeckoTerminal. Not financial advice.*

## Publication note (added 15 Dec 2026, after the lock; definitions unchanged)

The checkpoint above was **not met**. The collector VM was lost, and with it
the original 11–12 Dec cohort log; those pools are not in the published
dataset and were not backfilled. Collection restarted 13 Dec 2026 under the
same locked definitions, and the frozen snapshot published with this repo
(data as of 2026-12-15T06:21:01Z, 1,558 pools) carries a large due-check
backlog (880), repeated transport/call-cap stops and 6 polls without run
records, all derived from the log. The builder decided on 15 Dec 2026 to
publish/submit that snapshot as-is with this failure disclosed in the README,
on the site and in the submission text, instead of treating the checkpoint
as silently waived. Nothing in the definitions, outcomes or analysis above
was changed to make the restarted data look better.
