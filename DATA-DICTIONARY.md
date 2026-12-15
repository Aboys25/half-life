# Half-Life data dictionary

Schema `half-life/cohort@1`. Source of truth: `data/cohort.jsonl`
(append-only, hash-chained; `enrollment`, `check` and `run` records).
Downloads flatten it to one row per pool. Definitions: PROTOCOL.md.
Data: CoinGecko / GeckoTerminal.

## Per pool
| Field | Meaning |
|---|---|
| `pool_address`, `pool_name`, `dex`, `base_token_id` | Solana pool identity as reported by CoinGecko onchain; name stripped of control/bidi characters |
| `pool_created_at_utc` | Birth, per CoinGecko. All check ages count from here |
| `enrolled_at_utc`, `enrollment_age_minutes` | When the cohort took the pool, and how old it already was |
| `birth_hour_utc` | Hour of birth, UTC (cohort dimension) |
| `price_usd`, `reserve_usd`, `fdv_usd` | Reference values AT ENROLLMENT; every outcome is measured against these |
| `volume_h1_usd`, `buys_h1`, `sells_h1`, `unique_traders_h1` | First-hour activity as reported at enrollment |
| `exit_impact_500_pct` | Constant-product estimate of a $500 exit (one side ~reserve/2); an estimate, not a quote |
| `status` | `dead`, `migrated_or_withdrawn`, `censored_unobservable`, `in_follow_up`, `survived_all_checks` |
| `event_interval_start_h/end_h` | Interval the event is known to have happened in (last known alive, first known event]; empty if none |
| `event_leg` | `price`, `price+reserve`, `reserve_with_price_distress`, `reserve_only` |
| `last_known_alive_hours` | Censoring time for the curve; 0 = enrollment |

## Per check age (1/3/6/12/24/72h, prefix `h{age}_`)
| Field | Meaning |
|---|---|
| `outcome` | `alive`, `dead`, `migrated_or_withdrawn`, `unobservable`; absent = not yet due/unchecked at snapshot |
| `leg`, `reason` | Which rule fired, or why unobservable |
| `price_drop_pct` | Enrollment price to cumulative minute-OHLCV low (pre-enrollment bars dropped) |
| `reserve_drop_pct` | Enrollment reserve to reserve at check time only |
| `ohlcv_bars` | Bars actually observed in the window; 0 is information |
| `due_at_utc`, `checked_at_utc` | Promised instant vs when the poll ran; OHLCV is pinned to due |

## Analysis (`docs/data.json`)
`curve` / `curve_migration_as_death`: per age — `at_risk` (known alive at the
previous age AND resolved at this one), `deaths`, `migrated_or_withdrawn`,
`unobservable`, `not_yet_due_or_unchecked`, `hazard`, product-limit
`survival`, Greenwood `survival_ci95`, `small_risk_set` (<10). Survival is
`null` past the last resolved risk set. `median_half_life` is null until
measured survival crosses 50%. `pilot` is a labelled aggregate of a different,
earlier sample and is never pooled in.

## Collection integrity (`docs/data.json` → `collector`)
| Field | Meaning |
|---|---|
| `polls` | Distinct poll instants in the log — any instant that enrolled, checked or recorded a run, not only run records |
| `polls_missing_run_record` | Polls that collected data but crashed before writing a run record; listed by timestamp, their calls are not in `api_calls_total` |
| `collection_gaps_over_60min` | Gaps between polls over 60 minutes (cadence is 30), with bounds and minutes. Cohorts born inside a gap are permanently missing, never backfilled |
| `api_calls_total`, `api_calls_note` | Recorded calls only (sum of run records), labelled as such |
| `due_backlog_after_last_poll` | Due checks the per-run call cap left for the next poll; late checks keep their pinned OHLCV window, reserve is at the later check time |

`scripts/audit.py` re-derives all of this plus per-horizon
resolved/dead/alive/censored/unobservable/pending and the PROTOCOL.md
checkpoint gate from `data/cohort.jsonl` alone, read-only, no API calls.
A pool unobservable at one age stays in follow-up: only a pool still
unobservable at its last due check has status `censored_unobservable`, and a
pool measured alive at an age is in the next interval's risk set.
