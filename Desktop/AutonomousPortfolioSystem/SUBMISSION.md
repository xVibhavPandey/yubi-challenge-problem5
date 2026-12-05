Submission Header: Problem 5 - Autonomous Portfolio Management System
Candidate Name: Vibhav Pandey
Institution & Roll Identifier: Vellore Institute of Technology (VIT Bhopal) | 23BCE11095
GitHub Repository Link: https://github.com/xVibhavPandey/[Insert Repo Name]
Target Commit Hash: de7b950214cf0690cbed85de1c7e626f6977d5b5

## 1. Problem Definition
Managing 50 distinct client accounts across a 504-day (two-year) horizon requires balancing return and fixed-income carry against individual client risk mandates, credit-rating floors, issuer exposure limits, duration bounds, and minimum cash reserves. Unconstrained agent decisions risk unsuitable trades or covenant breaches under shifting market regimes; the system must enforce zero compliance breaches while keeping a complete audit trail.

## 2. Solution Approach with Usecase
1. Define a fixed-income and credit universe across Sovereign Debt, Sovereign Bonds, IG Corporate Bonds, Securitized ABS, High-Yield Credit, and Structured Credit with credit ratings, durations, and spread dynamics.
2. Generate 50 client accounts across Conservative, Moderate, and Aggressive mandates with tailored cash reserves, turnover caps, restricted tickers/issuers, and rating floors.
3. Run a 504-day simulation where periodic rebalancing passes each account through signal scoring, order proposal, deterministic compliance validation/clamping, reflection retry, and execution.
4. Persist daily NAV snapshots and trade audit records, run post-run invariant checks, and inspect outputs via CLI or Streamlit.
*Trade-off & Rationale*: Hard code-level compliance clamping and blocking are paired with LangGraph reflection rather than prompt-only rules so mandate boundaries hold deterministically regardless of upstream signal noise.

## 3. User Interface Design
The Streamlit dashboard (`src/app.py`) provides a simulation seed slider, an adversarial volatility and credit-spread stress toggle, KPI cards (50 mandates, 504-day horizon, breach count, storage backend), a zero-breach verification banner, a mandate-tier summary table, per-client NAV trajectory charts, and a filterable compliance audit ledger (`APPROVED`, `ADJUSTED`, `BLOCKED`, `HOLD`).

## 4. System Architecture & Technical Approach
Each rebalancing step executes a typed `PortfolioAgentState` via `langgraph.StateGraph` (`signal_agent -> allocation_agent -> compliance_gatekeeper -> [reflect -> allocation_agent | execute -> execution_agent]`). Signals rank eligible instruments using yield carry, momentum, and spread stress scaled by volatility. Pydantic `TradeProposal` models enforce schema validation, `compliance.py` applies deterministic rule enforcement and clamping, and `storage.py` persists results to MySQL (with SQLite fallback).

## 5. Invariants, Concurrency & Edge Conditions
*Non-Negotiable Invariants*: Zero credit-rating floor violations, zero restricted-ticker or restricted-issuer holdings, zero single-position, issuer, or high-yield cap breaches, non-negative cash above minimum reserves, and explicit post-run invariant verification.
*Edge & Adversarial Conditions*: Covered in `tests/test_invariants.py` across high-yield/rating-ineligible blocks, oversized orders exceeding cash/turnover/position caps, zero-holding sells, sub-minimum notionals, and a high-volatility/widening-spread stress regime across multiple seeds.

## 6. Empirical Benchmarks & Performance Metrics
*Environment & Assumptions*: Python runtime in `newenv` with NumPy, Pandas, Pydantic, and LangGraph; 50 accounts over 504 business days starting 2025-01-02, 8 bps transaction cost + 4 bps slippage, 6.5% annualized risk-free rate, rebalancing every 5 trading days after a 20-day lookback.
*Results*: Full 50-account x 504-day simulation (25,200 account-day snapshots) and unit/invariant tests run in ~30 seconds, achieving **0 compliance breaches** (`Zero Breaches: True`) and reporting 2-year return, Sharpe, Sortino, and max drawdown per mandate tier.

## 7. Trade-Off Analysis & Scalability Limits
*Trade-Offs*: Sequential per-account state evaluation prioritizes strict deterministic state isolation and clean auditability over multi-process parallelism; SQLite fallback ensures zero-friction runs when a MySQL server is not running.
*10x Scale Bottlenecks & Remediation*: At 10x scale (500 accounts or 5,000+ days), Python loops over accounts/days and row-level inserts become bottlenecks. Remediation: vectorize signal/portfolio math in NumPy/Pandas, batch SQL writes, and shard account simulations across worker processes.

## 8. AI Assistance Audit Log
AI coding assistants were used to scaffold modular Python components, LangGraph state routing, tests, and documentation drafts.
*Flawed Logic Diagnosed & Fix*: First, `compliance_node` in `agents.py` accessed `decision.approved_notional` instead of `decision.adjusted_notional` on `ComplianceDecision`, causing an `AttributeError` during graph execution; fixed the attribute reference. Second, initial weight clamping did not account for post-fee NAV reduction (`total_val - notional * cost_rate`) or multi-day price drift above caps, resulting in 88 weight/issuer breaches; fixed by clamping against post-fee NAV with a drift margin and trimming over-cap drift during allocation.
