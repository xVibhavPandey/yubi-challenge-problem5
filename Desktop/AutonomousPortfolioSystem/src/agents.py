from typing import TypedDict
from src.config import ASSET_UNIVERSE, RATING_RANK
from src.compliance import TradeProposal, validate_and_enforce_compliance
from src.clients import AccountState

try:
    from langgraph.graph import StateGraph, END
    HAS_LANGGRAPH = True
except ImportError:
    HAS_LANGGRAPH = False


class PortfolioAgentState(TypedDict):
    account: AccountState
    prices: dict[str, float]
    spreads_bps: dict[str, float]
    momentum_scores: dict[str, float]
    cost_rate: float
    max_retries: int
    retry_count: int
    feedback: str
    proposal: TradeProposal | None
    status: str
    approved: bool
    approved_notional: float
    reasons: list[str]
    executed_summary: str


def _eligible_assets(
    account: AccountState,
    spreads_bps: dict[str, float],
) -> list[str]:
    prof = account.profile
    valid: list[str] = []
    for ticker, meta in ASSET_UNIVERSE.items():
        _, issuer, rating, risk_score, _, _, _, _ = meta
        if ticker in prof.restricted_tickers or issuer in prof.restricted_issuers:
            continue
        if risk_score > prof.max_asset_risk_score:
            continue
        if RATING_RANK.get(rating, 99) > RATING_RANK.get(prof.min_credit_rating, 1):
            continue
        if rating in {"BB", "B"} and prof.max_high_yield_weight <= 0.0:
            continue
        valid.append(ticker)
    return valid or ["TBILL_SOV"]


def signal_node(state: PortfolioAgentState) -> PortfolioAgentState:
    account = state["account"]
    spreads = state["spreads_bps"]
    mom = state["momentum_scores"]
    eligible = _eligible_assets(account, spreads)

    ranked = sorted(
        eligible,
        key=lambda t: (
            ASSET_UNIVERSE[t][5] * 0.5
            + mom.get(t, 0.0) * 1.5
            - (spreads.get(t, 100.0) / 10_000.0) * 0.4
        )
        / max(ASSET_UNIVERSE[t][7], 0.001),
        reverse=True,
    )
    return {
        **state,
        "reasons": state["reasons"] + [f"Signal ranked top asset: {ranked[0]}"],
    }


def allocation_node(state: PortfolioAgentState) -> PortfolioAgentState:
    account = state["account"]
    prices = state["prices"]
    spreads = state["spreads_bps"]
    mom = state["momentum_scores"]
    total_val = account.total_value(prices)

    weights = account.current_weights(prices)
    for held_ticker, units in account.holdings.items():
        if units > 0 and weights.get(held_ticker, 0.0) > account.profile.max_single_position_weight * 0.88:
            target_sell_val = max(
                0.0,
                (weights[held_ticker] - account.profile.max_single_position_weight * 0.80) * total_val,
            )
            if target_sell_val >= 50.0:
                return {
                    **state,
                    "proposal": TradeProposal(
                        client_id=account.profile.client_id,
                        ticker=held_ticker,
                        side="SELL",
                        target_notional=target_sell_val,
                        rationale="Trim position drift inside mandate weight cap",
                    ),
                }

    eligible = _eligible_assets(account, spreads)
    ranked = sorted(
        eligible,
        key=lambda t: (
            ASSET_UNIVERSE[t][5] * 0.5
            + mom.get(t, 0.0) * 1.5
            - (spreads.get(t, 100.0) / 10_000.0) * 0.4
        )
        / max(ASSET_UNIVERSE[t][7], 0.001),
        reverse=True,
    )

    retry_idx = min(state["retry_count"], len(ranked) - 1)
    chosen_ticker = ranked[retry_idx] if state["feedback"] else ranked[0]

    for held_ticker, units in account.holdings.items():
        if units > 0 and (
            mom.get(held_ticker, 0.0) < -0.02 or spreads.get(held_ticker, 0.0) > 450.0
        ):
            sell_notional = units * prices[held_ticker] * 0.5
            proposal = TradeProposal(
                client_id=account.profile.client_id,
                ticker=held_ticker,
                side="SELL",
                target_notional=sell_notional,
                rationale="De-risk position on negative momentum or spread widening",
            )
            return {**state, "proposal": proposal}

    base_wt = (
        0.07
        if account.profile.risk_tier == "Conservative"
        else (0.11 if account.profile.risk_tier == "Moderate" else 0.15)
    )
    if state["feedback"]:
        base_wt *= 0.6

    proposal = TradeProposal(
        client_id=account.profile.client_id,
        ticker=chosen_ticker,
        side="BUY",
        target_notional=total_val * base_wt,
        rationale=(
            f"Allocate {base_wt:.1%} to {chosen_ticker} ({ASSET_UNIVERSE[chosen_ticker][2]})"
            + (f" after reflection: {state['feedback']}" if state["feedback"] else "")
        ),
    )
    return {**state, "proposal": proposal}


def compliance_node(state: PortfolioAgentState) -> PortfolioAgentState:
    proposal = state["proposal"]
    if proposal is None:
        return {
            **state,
            "status": "HOLD",
            "approved": False,
            "approved_notional": 0.0,
            "feedback": "",
        }

    decision = validate_and_enforce_compliance(
        account=state["account"],
        proposal=proposal,
        prices=state["prices"],
        cost_rate=state["cost_rate"],
    )

    next_feedback = decision.feedback_for_agent if decision.status == "BLOCKED" else ""
    next_retry = state["retry_count"] + (1 if decision.status == "BLOCKED" else 0)

    return {
        **state,
        "status": decision.status,
        "approved": decision.approved,
        "approved_notional": decision.adjusted_notional,
        "reasons": state["reasons"] + decision.reasons,
        "feedback": next_feedback,
        "retry_count": next_retry,
    }


def should_reflect_or_execute(state: PortfolioAgentState) -> str:
    if state["status"] == "BLOCKED" and state["retry_count"] <= state["max_retries"]:
        return "reflect"
    return "execute"


def execution_node(state: PortfolioAgentState) -> PortfolioAgentState:
    account = state["account"]
    proposal = state["proposal"]
    prices = state["prices"]
    cost_rate = state["cost_rate"]

    if not state["approved"] or proposal is None or state["approved_notional"] <= 0:
        final_status = "BLOCKED" if state["status"] == "BLOCKED" else "HOLD"
        return {**state, "status": final_status, "executed_summary": f"{final_status} / NO_TRADE"}

    ticker = proposal.ticker
    price = prices[ticker]
    notional = state["approved_notional"]
    fee = notional * cost_rate

    if proposal.side == "BUY":
        units_bought = notional / price
        account.cash -= notional + fee
        account.holdings[ticker] = account.holdings.get(ticker, 0.0) + units_bought
        summary = f"BUY {units_bought:.4f} {ticker} (${notional:.2f}, fee ${fee:.2f})"
    else:
        units_to_sell = min(account.holdings.get(ticker, 0.0), notional / price)
        proceeds = units_to_sell * price
        account.cash += proceeds - fee
        account.holdings[ticker] = account.holdings.get(ticker, 0.0) - units_to_sell
        summary = f"SELL {units_to_sell:.4f} {ticker} (${proceeds:.2f}, fee ${fee:.2f})"

    return {**state, "executed_summary": summary}


def build_portfolio_graph():
    if not HAS_LANGGRAPH:
        return None

    graph = StateGraph(PortfolioAgentState)
    graph.add_node("signal_agent", signal_node)
    graph.add_node("allocation_agent", allocation_node)
    graph.add_node("compliance_gatekeeper", compliance_node)
    graph.add_node("execution_agent", execution_node)

    graph.set_entry_point("signal_agent")
    graph.add_edge("signal_agent", "allocation_agent")
    graph.add_edge("allocation_agent", "compliance_gatekeeper")
    graph.add_conditional_edges(
        "compliance_gatekeeper",
        should_reflect_or_execute,
        {
            "reflect": "allocation_agent",
            "execute": "execution_agent",
        },
    )
    graph.add_edge("execution_agent", END)
    return graph.compile()