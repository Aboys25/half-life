"""Half-Life: how long new Solana pools actually live.

A prospective birth-cohort survival study. Newborn pools are enrolled
minutes after creation through CoinGecko's onchain megafilter — never a
trending list, which by construction only contains survivors — and checked
at ages 1/3/6/12/24/72 hours against definitions locked in PROTOCOL.md
before the first call. Discrete-time Kaplan–Meier with censoring shown,
migration as its own competing outcome, missingness as its own table, and
the full per-pool dataset open.

No predictions, no agents, no wallet, no key needed to rebuild: a fresh
clone regenerates every number, curve, report and download from the
committed hash-chained cohort log in ``data/``.
"""

SCHEMA_VERSION = "half-life/cohort@1"
ATTRIBUTION = "Data: CoinGecko / GeckoTerminal"
EVENT_DEFINITION = (
    "Dead = the minute-OHLCV low since enrollment fell to at most 50% of "
    "the enrollment price, OR reserve at check time is at most 50% of "
    "enrollment reserve with the price low also down at least 25%. "
    "Migrated/withdrawn = reserve halved without that price distress (the "
    "migration shape; censored in the primary curve, death in the "
    "sensitivity curve). Unobservable = no OHLCV bars and no reserve "
    "halving; never counted as alive. Locked in PROTOCOL.md before "
    "collection."
)
SAMPLE_DEFINITION = (
    "Birth cohort: CoinGecko onchain megafilter, networks=solana, "
    "pool_created_hour_max=1, reserve_in_usd_min=500, newest first, page 1, "
    "one poll every 30 minutes, pools eligible only if created at most 30 "
    "minutes before the poll, at most 20 per poll, never re-enrolled. No "
    "trending list, no quality / GT Score / volume filter. NOT the whole "
    "Solana market."
)
BIAS = [
    "The $500 reserve floor excludes pools born thinner than that — "
    "plausibly the deadliest births. Every rate is a rate above that floor, "
    "on page 1, at a 30-minute cadence.",
    "The cadence samples time, not every birth: newest-first page 1 every "
    "30 minutes takes the most recent births of each half hour, so busy "
    "minutes are under-sampled relative to quiet ones.",
    "Reference price/reserve are at enrollment, minutes after birth. A pool "
    "that already halved between birth and enrollment starts from its "
    "enrollment values; that bias overstates survival.",
    "Reserve is observable only at check times. Liquidity that vanished and "
    "returned between checks is invisible to the reserve leg.",
    "Migration cannot be proven from pool data alone. Reserve-only exits "
    "are their own category, censored in the primary curve and counted as "
    "deaths in the sensitivity curve printed beside it — the gap between "
    "the two curves is the size of that uncertainty.",
    "Unobservable is not random: in the pilot, every unresolvable pool sat "
    "in the thinnest reserve bucket. The pools likeliest to die are also "
    "the likeliest to be too quiet to measure, so missingness is reported "
    "by cohort and censored pools are never survivors.",
    "Interval-censored: checks at 1/3/6/12/24/72h mean we know the interval "
    "a pool died in, not the minute. Any median half-life is a labelled "
    "interpolation between measured ages.",
    "A measurement wart, locked in with the protocol and published rather "
    "than patched mid-study: later checks use coarser OHLCV bars (5/15 "
    "minutes) and bars starting before enrollment are dropped, so a pool "
    "whose only trades happened in its first minutes can be measured alive "
    "at 1h and unobservable at 3h. Part of the rising unobservable share at "
    "later ages is that artifact, not market silence — one more reason "
    "unobservable is censored and counted, never called dead or alive.",
    "Collection gaps are derived from the log and printed with the data "
    "(collector.collection_gaps_over_60min). Cohorts born during a gap are "
    "permanently missing: not backfilled, not imputed, and no cadence claim "
    "is made across a gap. A late check still reads its pinned OHLCV window, "
    "but its reserve leg is reserve at the later check time.",
    "Days of one market regime, not years; 72h survival exists only for the "
    "earliest births. A running instrument, not a law of nature.",
]
