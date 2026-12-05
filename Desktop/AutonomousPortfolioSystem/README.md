# Autonomous Portfolio Management System (Yubi Engineering Challenge — Problem 5)

Multi-agent fixed-income and mandate portfolio management system simulating 50 client accounts across 504 trading days (2 years) with deterministic credit-rating, counterparty, duration, cash-reserve, and turnover covenant enforcement.

## Architecture & Flow
1. Market & Mandate Initialization (`src/config.py`, `src/market_data.py`, `src/clients.py`): Generates correlated fixed-income/credit price and spread series alongside 50 client mandates (`Conservative`, `Moderate`, `Aggressive`).
2. LangGraph Multi-Agent Loop (`src/agents.py`): Executes `Signal Agent -> Allocation Agent -> Compliance Gatekeeper -> Execution Agent`, routing blocked proposals back for reflection/re-sizing before execution.
3. Hard Compliance & Audit (`src/compliance.py`, `src/audit.py`, `src/storage.py`): Enforces suitability, issuer, duration, and cash invariants deterministically, persists snapshots/audit logs, and verifies zero breaches.

## One-Command Run (Under 3 Minutes)
From the repository root:

```bash
pytest -q && python -m src.run