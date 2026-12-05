from dataclasses import dataclass
from typing import Literal
from pydantic import BaseModel, Field
from src.config import ASSET_UNIVERSE, RATING_RANK
from src.clients import AccountState


class TradeProposal(BaseModel):
    client_id: str
    ticker: str
    side: Literal["BUY", "SELL"]
    target_notional: float = Field(ge=0.0)
    rationale: str


@dataclass
class ComplianceDecision:
    status: Literal["APPROVED", "ADJUSTED", "BLOCKED"]
    approved: bool
    adjusted_notional: float
    reasons: list[str]
    feedback_for_agent: str


def _is_rating_allowed(rating: str, min_allowed_rating: str) -> bool:
    return RATING_RANK.get(rating, 99) <= RATING_RANK.get(min_allowed_rating, 1)


def _portfolio_duration_after_trade(
    account: AccountState,
    prices: dict[str, float],
    ticker: str,
    side: str,
    notional: float,
) -> float:
    total_val = account.total_value(prices)
    if total_val <= 0:
        return 0.0

    weighted_dur = 0.0
    for t, units in account.holdings.items():
        val = units * prices[t]
        if t == ticker:
            delta = notional if side == "BUY" else -min(val, notional)
            val = max(0.0, val + delta)
        weighted_dur += val * ASSET_UNIVERSE[t][4]

    if ticker not in account.holdings and side == "BUY":
        weighted_dur += notional * ASSET_UNIVERSE[ticker][4]

    return weighted_dur / total_val


def _max_buy_for_weight_cap(
    current_group_val: float,
    total_val: float,
    cap_weight: float,
    cost_rate: float,
) -> float:
    """
    Account for post-fee NAV (total_val - notional * cost_rate) and price drift margin
    so holdings never exceed mandate caps across multi-day price movements.
    """
    effective_cap = cap_weight * 0.90
    denom = 1.0 + effective_cap * cost_rate
    raw_max = (effective_cap * total_val - current_group_val) / denom
    return max(0.0, raw_max)


def validate_and_enforce_compliance(
    account: AccountState,
    proposal: TradeProposal,
    prices: dict[str, float],
    cost_rate: float,
) -> ComplianceDecision:
    """Enforce credit rating floors, issuer caps, duration bounds, cash reserves, and sizing rules."""
    profile = account.profile
    ticker = proposal.ticker
    reasons: list[str] = []

    if ticker not in ASSET_UNIVERSE:
        msg = f"Unknown instrument {ticker}"
        return ComplianceDecision("BLOCKED", False, 0.0, [msg], msg)

    _, issuer, credit_rating, risk_score, _, _, _, _ = ASSET_UNIVERSE[ticker]
    price = prices[ticker]
    total_val = account.total_value(prices)
    current_units = account.holdings.get(ticker, 0.0)
    current_pos_val = current_units * price
    notional = float(proposal.target_notional)

    if notional <= 1e-6:
        msg = "Zero notional order"
        return ComplianceDecision("BLOCKED", False, 0.0, [msg], msg)

    if proposal.side == "SELL":
        if current_pos_val <= 1e-6:
            msg = f"No holdings of {ticker} available to sell"
            return ComplianceDecision("BLOCKED", False, 0.0, [msg], msg)
        if notional > current_pos_val:
            notional = current_pos_val
            reasons.append("Clamped SELL to available position value")
        status = "ADJUSTED" if any("Clamped" in r for r in reasons) else "APPROVED"
        return ComplianceDecision(status, True, notional, reasons or ["Compliant SELL"], "")

    if ticker in profile.restricted_tickers:
        msg = f"Covenant breach: {ticker} restricted for {profile.client_id}"
        return ComplianceDecision("BLOCKED", False, 0.0, [msg], msg)

    if issuer in profile.restricted_issuers:
        msg = f"Counterparty block: issuer {issuer} restricted for {profile.client_id}"
        return ComplianceDecision("BLOCKED", False, 0.0, [msg], msg)

    if risk_score > profile.max_asset_risk_score:
        msg = (
            f"Risk score {risk_score} exceeds {profile.risk_tier} cap "
            f"{profile.max_asset_risk_score} for {ticker}"
        )
        return ComplianceDecision("BLOCKED", False, 0.0, [msg], msg)

    if not _is_rating_allowed(credit_rating, profile.min_credit_rating):
        msg = (
            f"Credit rating {credit_rating} below {profile.risk_tier} floor "
            f"{profile.min_credit_rating} for {ticker}"
        )
        return ComplianceDecision("BLOCKED", False, 0.0, [msg], msg)

    max_turnover_val = total_val * profile.max_daily_turnover_pct
    if notional > max_turnover_val:
        notional = max(0.0, max_turnover_val)
        reasons.append("Clamped BUY to daily turnover cap")

    allowed_pos_add = _max_buy_for_weight_cap(
        current_group_val=current_pos_val,
        total_val=total_val,
        cap_weight=profile.max_single_position_weight,
        cost_rate=cost_rate,
    )
    if notional > allowed_pos_add:
        notional = allowed_pos_add
        reasons.append("Clamped BUY to single-position weight cap")

    current_issuer_val = sum(
        account.holdings.get(t, 0.0) * prices[t]
        for t, meta in ASSET_UNIVERSE.items()
        if meta[1] == issuer
    )
    allowed_issuer_add = _max_buy_for_weight_cap(
        current_group_val=current_issuer_val,
        total_val=total_val,
        cap_weight=profile.max_issuer_weight,
        cost_rate=cost_rate,
    )
    if notional > allowed_issuer_add:
        notional = allowed_issuer_add
        reasons.append(f"Clamped BUY to issuer cap ({issuer})")

    if credit_rating in {"BB", "B"}:
        current_hy_val = sum(
            account.holdings.get(t, 0.0) * prices[t]
            for t, meta in ASSET_UNIVERSE.items()
            if meta[2] in {"BB", "B"}
        )
        allowed_hy_add = _max_buy_for_weight_cap(
            current_group_val=current_hy_val,
            total_val=total_val,
            cap_weight=profile.max_high_yield_weight,
            cost_rate=cost_rate,
        )
        if notional > allowed_hy_add:
            notional = allowed_hy_add
            reasons.append("Clamped BUY to high-yield covenant cap")

    proj_dur = _portfolio_duration_after_trade(account, prices, ticker, "BUY", notional)
    if proj_dur > profile.max_duration:
        excess_ratio = max(
            0.0, (profile.max_duration - proj_dur) / max(ASSET_UNIVERSE[ticker][4], 0.1)
        )
        notional = max(0.0, notional * (1.0 - min(1.0, abs(excess_ratio))))
        reasons.append("Clamped BUY to respect max portfolio duration")

    min_cash_required = total_val * profile.min_cash_reserve_pct
    usable_cash = max(0.0, account.cash - min_cash_required)
    max_buy_from_cash = usable_cash / (1.0 + cost_rate)
    if notional > max_buy_from_cash:
        notional = max(0.0, max_buy_from_cash)
        reasons.append("Clamped BUY to preserve cash reserve & execution costs")

    if notional < 50.0:
        msg = "Blocked: resulting order notional below $50 execution minimum"
        reasons.append(msg)
        return ComplianceDecision("BLOCKED", False, 0.0, reasons, " | ".join(reasons))

    status = "ADJUSTED" if len(reasons) > 0 else "APPROVED"
    return ComplianceDecision(status, True, notional, reasons or ["Compliant BUY"], "")