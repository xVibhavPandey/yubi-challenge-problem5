import numpy as np
import pandas as pd
from src.config import ASSET_UNIVERSE, RATING_RANK, RISK_FREE_DAILY_RATE
from src.clients import AccountState


def verify_zero_breaches(
    accounts: list[AccountState],
    nav_df: pd.DataFrame,
    final_prices: dict[str, float],
) -> tuple[bool, list[str]]:
    breaches: list[str] = []

    for acc in accounts:
        prof = acc.profile
        tot_val = acc.total_value(final_prices)

        if acc.cash < -1e-6:
            breaches.append(f"{prof.client_id}: negative cash {acc.cash:.2f}")

        min_cash = tot_val * prof.min_cash_reserve_pct
        if acc.cash < min_cash - 1e-2:
            breaches.append(f"{prof.client_id}: cash {acc.cash:.2f} below reserve {min_cash:.2f}")

        weights = acc.current_weights(final_prices)
        issuer_weights: dict[str, float] = {}
        hy_weight = 0.0

        for ticker, units in acc.holdings.items():
            if units > 1e-9:
                _, issuer, rating, risk_score, _, _, _, _ = ASSET_UNIVERSE[ticker]
                if ticker in prof.restricted_tickers:
                    breaches.append(f"{prof.client_id}: holds restricted {ticker}")
                if issuer in prof.restricted_issuers:
                    breaches.append(f"{prof.client_id}: holds restricted issuer {issuer}")
                if risk_score > prof.max_asset_risk_score:
                    breaches.append(
                        f"{prof.client_id}: risk score {risk_score} > cap {prof.max_asset_risk_score} on {ticker}"
                    )
                if RATING_RANK.get(rating, 99) > RATING_RANK.get(prof.min_credit_rating, 1):
                    breaches.append(
                        f"{prof.client_id}: rating {rating} weaker than floor {prof.min_credit_rating} on {ticker}"
                    )

                wt = weights.get(ticker, 0.0)
                if wt > prof.max_single_position_weight + 1e-4:
                    breaches.append(
                        f"{prof.client_id}: {ticker} weight {wt:.2%} > cap {prof.max_single_position_weight:.2%}"
                    )
                issuer_weights[issuer] = issuer_weights.get(issuer, 0.0) + wt
                if rating in {"BB", "B"}:
                    hy_weight += wt

        for iss, i_wt in issuer_weights.items():
            if i_wt > prof.max_issuer_weight + 1e-4:
                breaches.append(
                    f"{prof.client_id}: issuer {iss} weight {i_wt:.2%} > cap {prof.max_issuer_weight:.2%}"
                )

        if hy_weight > prof.max_high_yield_weight + 1e-4:
            breaches.append(
                f"{prof.client_id}: high-yield weight {hy_weight:.2%} > cap {prof.max_high_yield_weight:.2%}"
            )

    return (len(breaches) == 0), breaches


def summarize_results(nav_df: pd.DataFrame, audit_df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for tier, grp in nav_df.groupby("risk_tier"):
        sharpes = []
        sortinos = []
        returns = []
        drawdowns = []

        for _, cgrp in grp.groupby("client_id"):
            cgrp = cgrp.sort_values("date")
            nav_vals = cgrp["nav"].to_numpy(dtype=float)
            tot_ret = (nav_vals[-1] / nav_vals[0] - 1.0) * 100.0
            returns.append(tot_ret)
            drawdowns.append(float(cgrp["drawdown"].max()) * 100.0)

            daily_rets = np.diff(nav_vals) / nav_vals[:-1]
            excess = daily_rets - RISK_FREE_DAILY_RATE
            std = float(np.std(excess, ddof=1)) if len(excess) > 1 else 0.0
            sharpe = (float(np.mean(excess)) / std) * np.sqrt(252.0) if std > 1e-9 else 0.0

            downside = excess[excess < 0]
            d_std = float(np.std(downside, ddof=1)) if len(downside) > 1 else 0.0
            sortino = (float(np.mean(excess)) / d_std) * np.sqrt(252.0) if d_std > 1e-9 else sharpe

            sharpes.append(sharpe)
            sortinos.append(sortino)

        tier_audits = audit_df[audit_df["risk_tier"] == tier]
        approved_cnt = int((tier_audits["status"] == "APPROVED").sum()) if not tier_audits.empty else 0
        adjusted_cnt = int((tier_audits["status"] == "ADJUSTED").sum()) if not tier_audits.empty else 0
        blocked_cnt = int((tier_audits["status"] == "BLOCKED").sum()) if not tier_audits.empty else 0

        rows.append(
            {
                "risk_tier": tier,
                "clients": int(grp["client_id"].nunique()),
                "avg_2yr_ret_pct": round(float(np.mean(returns)), 2),
                "sharpe": round(float(np.mean(sharpes)), 2),
                "sortino": round(float(np.mean(sortinos)), 2),
                "avg_max_dd_pct": round(float(np.mean(drawdowns)), 2),
                "approved": approved_cnt,
                "adjusted": adjusted_cnt,
                "blocked": blocked_cnt,
            }
        )
    return pd.DataFrame(rows)