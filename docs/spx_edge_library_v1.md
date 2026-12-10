# SPX Statistical Edge Library — research v1

The library accepts externally labelled historical events. It does NOT derive events from raw candles yet, certify data provenance or provide an execution signal. Use local Streamlit for sensitive datasets; never commit personal trades or account information.

## Setup definitions to freeze before labelling
Each version must specify bar timeframe, session and exchange timezone, trigger, entry convention (strictly after signal), stop, target, time limit and cost model. Initial research hypotheses:
- DEM_REJECTION: breach of the point-in-time daily expected move followed by a close back inside; enter on the next executable bar. Test high/low separately using rules versions.
- VWAP_REVERSION: predefined displacement from VWAP followed by rejection; use a documented traded volume proxy and a frozen or explicitly dynamic target rule.
- GAMMA_FLIP_BREAKOUT: confirmed close across the published gamma flip; use only estimates available by signal time, distinguish 0DTE and full chain.
- VALUE_AREA_REJECTION: breach and return inside a predeclared volume profile value area; avoid recalculating the profile using future bars.
- OPENING_RANGE_BREAKOUT: close beyond a completed, fixed opening range; distinguish sessions and long/short variants.

These are hypotheses, not fully specified executable strategies. Do not mix direction-specific variants, timeframe, fill conventions or instrument mappings within one rules version. Record untriggered candidates separately in the research archive. SPX index prices, ES futures and broker SPX500 prices are not interchangeable. Daily map values cannot be reconstructed using revised options snapshots. Preserve source, publication timestamps, instrument and version of each feature; aggregate feature_available_at is the latest input availability timestamp.

## CSV contract
Use the downloadable empty template in the Jane Street workspace. One row per completed event. Required fields:
- event_id, setup (one of the five keys), instrument, rules_version, regime
- signal_at, feature_available_at, entry_at, exit_at (ISO 8601 with offset)
- direction (LONG/SHORT), entry, stop, target, exit_price, exit_reason (TARGET/STOP/TIMEOUT/OTHER)
- cost_points (total round-trip costs in instrument points, do not double count slippage already reflected in fills), source, quality (VALID only).

For bar-based labelling, document adverse-first resolution when both stop and target occur in the same bar unless higher-resolution data resolves order, and model gap fills realistically. Stop losses can exceed 1R. Timeouts remain in the sample. No selecting only trades which won or hit barriers.

## Fixed holdout
Declare one cutoff before looking at holdout results. Each group uses only complete pre-cutoff events to calculate the training frequency; events crossing the cutoff are purged, overlapping positions within each group excluded. Holdout metrics include average net R, win rate, stressed cost EV, cumulative-R drawdown (not account drawdown), and a Brier score against a frozen training frequency. A positive holdout mean alone is not validation. No pooling across groups. Minimum 100 training and 50 holdout events are provisional sample screening thresholds, not proof of significance. Repeated holdout inspection creates selection bias.

## Outstanding
Acquire historical intraday candles and timestamped premarket maps; implement deterministic trigger/label generation and event coverage audit; add session-block uncertainty, walk-forward folds, calibration curves and comparisons against matched baselines; add a separate pre/post decision journal; review policy and tail risk independently. Existing Committee remains in ABSTAIN for Jane Street, regardless of research metrics.
