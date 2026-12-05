from dataclasses import dataclass, field
import numpy as np
from src.config import INITIAL_CAPITAL_PER_CLIENT, RISK_TIER_POLICY


@dataclass
class ClientProfile:
    client_id: str
    name: str
    mandate_type: str
    risk_tier: str
    max_asset_risk_score: int
    min_credit_rating: str
    max_single_position_weight: float
    max_issuer_weight: float
    max_high_yield_weight: float
    min_duration: float
    max_duration: float
    min_cash_reserve_pct: float
    max_daily_turnover_pct: float
    restricted_tickers: list[str] = field(default_factory=list)
    restricted_issuers: list[str] = field(default_factory=list)


@dataclass
class AccountState:
    profile: ClientProfile
    cash: float
    holdings: dict[str, float] = field(default_factory=dict)
    realized_pnl: float = 0.0
    peak_value: float = INITIAL_CAPITAL_PER_CLIENT

    def total_value(self, current_prices: dict[str, float]) -> float:
        positions_val = sum(
            units * current_prices[ticker]
            for ticker, units in self.holdings.items()
            if units > 0
        )
        return self.cash + positions_val

    def current_weights(self, current_prices: dict[str, float]) -> dict[str, float]:
        tot = self.total_value(current_prices)
        if tot <= 0:
            return {}
        return {
            ticker: (units * current_prices[ticker]) / tot
            for ticker, units in self.holdings.items()
            if units > 0
        }


def generate_50_clients(seed: int = 42, num_clients: int = 50) -> list[AccountState]:
    """Create distinct fixed-income & credit mandates across Conservative, Moderate, and Aggressive tiers."""
    rng = np.random.default_rng(seed)
    tiers = ["Conservative", "Moderate", "Aggressive"]
    mandates = {
        "Conservative": "Treasury & IG Liability Mandate",
        "Moderate": "Balanced Credit & ABS Mandate",
        "Aggressive": "Yield-Enhanced & Structured Credit Mandate",
    }
    issuer_pool = ["NBFC_PRIME_02", "IND_CORP_03", "CR_HY_04", "STRUC_HY_05"]
    ticker_pool = ["BBB_MID_CORP", "BB_HY_CREDIT", "B_STRUC_HY", "AA_ABS"]

    accounts: list[AccountState] = []
    for i in range(1, num_clients + 1):
        tier = tiers[(i - 1) % len(tiers)]
        policy = RISK_TIER_POLICY[tier]
        initial_cash = float(rng.choice([100_000.0, 250_000.0, 500_000.0, 1_000_000.0]))

        restricted_tickers: list[str] = []
        restricted_issuers: list[str] = []
        if i % 4 == 0:
            restricted_issuers.append(issuer_pool[i % len(issuer_pool)])
        if i % 6 == 0:
            restricted_tickers.append(ticker_pool[i % len(ticker_pool)])

        profile = ClientProfile(
            client_id=f"YUBI-{i:03d}",
            name=f"Mandate Account {i:02d}",
            mandate_type=mandates[tier],
            risk_tier=tier,
            max_asset_risk_score=policy["max_asset_risk_score"],
            min_credit_rating=policy["min_credit_rating"],
            max_single_position_weight=policy["max_single_position_weight"],
            max_issuer_weight=policy["max_issuer_weight"],
            max_high_yield_weight=policy["max_high_yield_weight"],
            min_duration=policy["min_duration"],
            max_duration=policy["max_duration"],
            min_cash_reserve_pct=policy["min_cash_reserve_pct"],
            max_daily_turnover_pct=policy["max_daily_turnover_pct"],
            restricted_tickers=sorted(set(restricted_tickers)),
            restricted_issuers=sorted(set(restricted_issuers)),
        )
        accounts.append(
            AccountState(
                profile=profile,
                cash=initial_cash,
                holdings={},
                realized_pnl=0.0,
                peak_value=initial_cash,
            )
        )

    return accounts