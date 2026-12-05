import pandas as pd
from src.config import SimulationConfig, ASSET_UNIVERSE
from src.market_data import generate_market_data
from src.clients import generate_50_clients
from src.agents import (
    PortfolioAgentState,
    build_portfolio_graph,
    signal_node,
    allocation_node,
    compliance_node,
    should_reflect_or_execute,
    execution_node,
)


def _compute_portfolio_duration(acc, prices: dict[str, float]) -> float:
    tot = acc.total_value(prices)
    if tot <= 0:
        return 0.0
    weighted = sum(
        units * prices[t] * ASSET_UNIVERSE[t][4]
        for t, units in acc.holdings.items()
        if units > 0
    )
    return weighted / tot


def run_two_year_simulation(config: SimulationConfig | None = None):
    cfg = config or SimulationConfig()
    cost_rate = (cfg.transaction_cost_bps + cfg.slippage_bps) / 10_000.0

    prices_df, spreads_df = generate_market_data(
        num_days=cfg.num_days,
        seed=cfg.seed,
        stress_regime=cfg.stress_regime,
    )
    accounts = generate_50_clients(seed=cfg.seed, num_clients=cfg.num_clients)
    compiled_graph = build_portfolio_graph()

    nav_records: list[dict] = []
    audit_logs: list[dict] = []

    lookback = 20
    for day_idx in range(len(prices_df)):
        date_str = str(prices_df.index[day_idx].date())
        today_prices = prices_df.iloc[day_idx].to_dict()
        today_spreads = spreads_df.iloc[day_idx].to_dict()

        if day_idx >= lookback:
            past_slice = prices_df.iloc[day_idx - lookback : day_idx + 1]
            momentum_scores = {
                col: float(past_slice[col].iloc[-1] / past_slice[col].iloc[0] - 1.0)
                for col in prices_df.columns
            }
        else:
            momentum_scores = {col: 0.002 for col in prices_df.columns}

        for acc in accounts:
            total_val = acc.total_value(today_prices)
            acc.peak_value = max(acc.peak_value, total_val)
            drawdown = (
                (acc.peak_value - total_val) / acc.peak_value if acc.peak_value > 0 else 0.0
            )

            if day_idx >= lookback and day_idx % 5 == 0:
                init_state: PortfolioAgentState = {
                    "account": acc,
                    "prices": today_prices,
                    "spreads_bps": today_spreads,
                    "momentum_scores": momentum_scores,
                    "cost_rate": cost_rate,
                    "max_retries": cfg.max_reflection_retries,
                    "retry_count": 0,
                    "feedback": "",
                    "proposal": None,
                    "status": "PENDING",
                    "approved": False,
                    "approved_notional": 0.0,
                    "reasons": [],
                    "executed_summary": "PENDING",
                }
                if compiled_graph is not None:
                    final_state = compiled_graph.invoke(init_state)
                else:
                    state = signal_node(init_state)
                    while True:
                        state = allocation_node(state)
                        state = compliance_node(state)
                        if should_reflect_or_execute(state) != "reflect":
                            break
                    final_state = execution_node(state)

                prop = final_state["proposal"]
                audit_logs.append(
                    {
                        "date": date_str,
                        "client_id": acc.profile.client_id,
                        "risk_tier": acc.profile.risk_tier,
                        "proposed_ticker": prop.ticker if prop else None,
                        "side": prop.side if prop else None,
                        "status": final_state["status"],
                        "proposed_notional": round(prop.target_notional, 2) if prop else 0.0,
                        "approved_notional": round(final_state["approved_notional"], 2),
                        "retries": final_state["retry_count"],
                        "action": final_state["executed_summary"],
                        "notes": " | ".join(final_state["reasons"]),
                    }
                )

            post_val = acc.total_value(today_prices)
            dur = _compute_portfolio_duration(acc, today_prices)
            nav_records.append(
                {
                    "date": date_str,
                    "client_id": acc.profile.client_id,
                    "risk_tier": acc.profile.risk_tier,
                    "nav": round(post_val, 2),
                    "cash": round(acc.cash, 2),
                    "duration_yrs": round(dur, 2),
                    "drawdown": round(drawdown, 4),
                }
            )

    return pd.DataFrame(nav_records), pd.DataFrame(audit_logs), accounts