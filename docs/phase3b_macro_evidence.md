# Phase 3B — macro evidence completion

This increment is based on main at 1b1f16754f26f8eaa4860f03017f55db5c06483b,
including the already integrated Jane Street research modules. It carries
forward the unfinished macro work from phase3b-macro-evidence. It does not
merge the independent compact-dashboard PR #14 or Simons research PR #12.

## What changes

- The version 2 archive remains backward readable: selected latest
  observations for CPI, industrial production, 10-year nominal/real Treasury
  yields, breakeven inflation and Chicago Fed NFCI may be shown with issuer
  attribution and official links. ICE BofA credit spread levels and raw
  histories remain unpublished; those two series are metadata-only.
- FRED's series notes and terms of use distinguish public-domain and
  citation-required observations from series requiring pre-approval.
  See https://fred.stlouisfed.org/legal/terms/ and individual series notes.
  Use in this personal research view is restricted to the selected latest
  observations; this is not a data redistribution service or AI-training
  dataset. Obtain additional rights for any broader use.
- Driver coverage distinguishes OBSERVED, METADATA_ONLY, STALE and MISSING.
  No missing value is a neutral score. A positive NFCI denotes above-average
  tightness; a real yield is a discount-rate context, not a directional forecast.
- An archive merge retains the previous observation when acquisition fails,
  accepts richer data for the exact same input and rejects a regime label
  that no longer corresponds to both selected CPI and IP inputs.
- The Druckenmiller assessment exposes dated driver evidence. Revised
  observations remain context-only; no new constructive vote, trade approval,
  probability, broker request or position sizing rule is added.

## Validation

Run the full regression and Streamlit health check in Phase 3 CI.
New tests use synthetic fixtures only. Verify the next scheduled archive
publication, followed by mobile rendering of the numerical/metadata coverage.
Actual values are supplied only by the qualified research producer, not by
test fixtures. No claim of historical vintage accuracy is made.

## Remaining work

Point-in-time macro history, calibrated cross-asset transmission and
regime-transition research; private licensed credit inputs; independently
validated execution and portfolio gates. Reconcile navigation changes from
PR #14 before releasing both UI increments.
