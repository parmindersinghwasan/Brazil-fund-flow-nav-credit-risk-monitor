# Brazil Fund Flow, NAV & Credit Risk Monitor

Monitors regulated Brazilian investment funds using official filings from Brazil's Securities and Exchange Commission (equivalent to SEBI in India or the SEC in the US).

## What this tool tells you
For every regulated fund on the last working day of the previous two completed months, the consolidated Excel output (`Brazil_CVM_Last_Day_Merged.xlsx`) tracks:

1. **Fund NAV & Size**
   - Net Asset Value (NAV), Total Assets, Unit Price, and Investor Count.
2. **Monthly Performance**
   - Places the last two month-end snapshots side by side so analysts can compare month-over-month unit price and total NAV movements.
3. **Subscription, Redemption & Breach Monitoring**
   - Formula-free static flags computed in Python (pandas) before export, eliminating Excel recalculation drift:
     - **`Subscription_Flag`** — `YES`, `NO`, or `DATA_ERROR`
     - **`Redemption_Flag`** — `YES`, `NO`, or `DATA_ERROR`
     - **`Activity_Status`** — `NO_ACTIVITY`, `SUBSCRIPTION_ONLY`, `REDEMPTION_ONLY`, `BOTH`, or `DATA_ERROR`
     - **`Breach_Flag`** — `OK`, `SUBSCRIPTION_BREACH` (`> 10.0%` of NAV), `REDEMPTION_BREACH` (`> 5.0%` of NAV), `BOTH_BREACH`, `NO_NAV`, or `DATA_ERROR`

## Credit Risk Relevance
- **Liquidity & run-risk early warning:** Large redemption spikes (`REDEMPTION_BREACH` > 5% of NAV) can precede forced asset sales, spread widening, or redemption gates.
- **Flow-vs-NAV divergence:** Comparing daily inflows and outflows against total NAV and investor count flags sudden balance-sheet contraction or crowded inflows.
- **Counterparty data controls:** `DATA_ERROR` and `NO_NAV` isolate bad prints or stale/zero-NAV records before they feed credit scorecards or onboarding reviews.
- **Analyst triage order:** Filter `Breach_Flag` for `DATA_ERROR` and `REDEMPTION_BREACH` first, then review two-month unit-price shifts for funds requiring deeper due diligence.

## Automation & Scheduling
- Automatically downloads the latest monthly filings via Selenium without manual browser clicks.
- Designed to run unattended on a recurring schedule via **Windows Task Scheduler** (`python Brazil_fund_monitor.py`).

## Quick Start
```bash
pip install -r requirements.txt
python Brazil_fund_monitor.py
