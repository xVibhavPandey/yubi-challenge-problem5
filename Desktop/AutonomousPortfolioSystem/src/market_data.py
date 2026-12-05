import numpy as np
import pandas as pd
from src.config import ASSET_UNIVERSE


def generate_market_data(
    num_days: int = 504,
    seed: int = 42,
    stress_regime: bool = False,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Generate deterministic or stress-tested daily prices and credit spreads (bps)."""
    rng = np.random.default_rng(seed)
    tickers = list(ASSET_UNIVERSE.keys())
    n_assets = len(tickers)

    corr = np.full((n_assets, n_assets), 0.55 if stress_regime else 0.30)
    np.fill_diagonal(corr, 1.0)
    chol = np.linalg.cholesky(corr)

    vol_mult = 1.85 if stress_regime else 1.0
    drift_shift = -0.00025 if stress_regime else 0.0

    mus = np.array([ASSET_UNIVERSE[t][6] + drift_shift for t in tickers])
    vols = np.array([ASSET_UNIVERSE[t][7] * vol_mult for t in tickers])
    base_spread_bps = np.array(
        [max(15.0, (ASSET_UNIVERSE[t][5] - 0.065) * 10_000.0) for t in tickers]
    )

    dates = pd.bdate_range(start="2025-01-02", periods=num_days)
    prices = np.zeros((num_days, n_assets), dtype=float)
    spreads = np.zeros((num_days, n_assets), dtype=float)
    prices[0, :] = 100.0
    spreads[0, :] = base_spread_bps

    spread_offset = 120.0 if stress_regime else 0.0
    for day in range(1, num_days):
        z = rng.standard_normal(n_assets)
        corr_z = chol @ z
        daily_returns = mus + vols * corr_z
        prices[day, :] = np.maximum(1.0, prices[day - 1, :] * np.exp(daily_returns))

        spread_shock = -corr_z * (12.0 if stress_regime else 6.0) + rng.normal(
            0.0, 4.0 if stress_regime else 2.5, size=n_assets
        )
        target_spread = base_spread_bps + spread_offset
        spreads[day, :] = np.clip(
            spreads[day - 1, :] + 0.15 * (target_spread - spreads[day - 1, :]) + spread_shock,
            10.0,
            1200.0,
        )

    return (
        pd.DataFrame(prices, index=dates, columns=tickers),
        pd.DataFrame(spreads, index=dates, columns=tickers),
    )