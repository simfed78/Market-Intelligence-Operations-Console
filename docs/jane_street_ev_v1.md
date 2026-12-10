# Jane Street-inspired engine — v1 (research only)

Purpose: separate decision quality from realized P&L. A losing outcome is not itself proof of a poor decision. This is a public-principles-inspired adaptation, not Jane Street proprietary methodology.

## Delivered
- Separate Committee assessment with explicit abstention, missing inputs and confidence.
- Dashboard workspace with hypothetical two-outcome net EV, reward/risk, break-even probability and user-defined sensitivity range.
- No changes to the existing action quorum, Risk Officer, portfolio limits or broker access. The fifth visible engine is not an extra vote.
- Existing Simons research branch is separate and is not merged or superseded here.

## Validation roadmap
1. Define the entry trigger, exit/timeout, invalidation, horizon, costs and fill convention before each study. Start with SPX Expected Move Rejection, VWAP Mean Reversion, Gamma Flip Breakout, Value Area Rejection and Opening Range Breakout. Preserve point-in-time daily, weekly, monthly, quarterly and yearly map data; never use future levels.
2. Collect timestamped outcomes, including non-triggered candidates and timeout exits, actual net payoffs, adverse/favorable excursion and conditional market regimes. Use appropriately traded volume proxies, not invented SPX volume. Distinguish options positioning estimates from observations.
3. Walk-forward validation: chronological held-out samples, purging overlapping labels, cost and slippage stress, uncertainty and calibration (Brier score/reliability). Do not interpret rank as probability or use the sensitivity range as a confidence interval. Require a defensible estimate of positive net EV and adequate sample evidence; otherwise abstain.
4. Only after independent validation add multi-outcome payoff distributions, Bayesian evidence updating without double counting, drawdown/tail risk and capped sizing research (fractional Kelly only as an optional research comparison, never automatic).
5. Add a pre-trade immutable decision journal: instrument, horizon, entry/target/stop, catalyst, invalidation, probability provenance, EV range, costs and risk limits. Post-trade log actual outcome separately from whether the ex-ante plan and execution were sound. Compare realized results to predicted distributions over a sample, not one outcome.
6. In a separate reviewed change, consider a fail-closed EV readiness gate for execution; do not activate it or change the current action policy in this release.

## Verification
Unit tests are included. Run make test and make preflight, then check the workspace and existing Committee/overview screens before merging. The hosted deployment is not changed by this branch.
