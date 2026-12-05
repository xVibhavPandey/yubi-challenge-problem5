from dataclasses import dataclass

TRADING_DAYS_TWO_YEARS = 504
INITIAL_CAPITAL_PER_CLIENT = 100_000.0
TRANSACTION_COST_BPS = 8.0
SLIPPAGE_BPS = 4.0
RISK_FREE_DAILY_RATE = 0.065 / 252.0

RATING_RANK = {
    "AAA": 1,
    "AA": 2,
    "A": 3,
    "BBB": 4,
    "BB": 5,
    "B": 6,
}

# ticker -> (instrument_type, issuer, credit_rating, risk_score 1..10, duration_yrs, annual_yield, daily_mu, daily_vol)
ASSET_UNIVERSE = {
    "TBILL_SOV": ("Sovereign Debt", "SOV_TREASURY", "AAA", 1, 0.5, 0.068, 0.00027, 0.0018),
    "GSEC_10Y": ("Sovereign Bond", "SOV_TREASURY", "AAA", 2, 7.5, 0.072, 0.00031, 0.0042),
    "AAA_CORP": ("IG Corporate Bond", "FIN_CORP_A", "AAA", 3, 4.0, 0.079, 0.00036, 0.0055),
    "AA_ABS": ("Securitized ABS", "POOL_ABS_01", "AA", 4, 3.2, 0.085, 0.00040, 0.0068),
    "A_FIN_NCD": ("IG Corporate Bond", "NBFC_PRIME_02", "A", 5, 3.8, 0.092, 0.00045, 0.0085),
    "BBB_MID_CORP": ("IG Corporate Bond", "IND_CORP_03", "BBB", 6, 4.5, 0.104, 0.00050, 0.0115),
    "BB_HY_CREDIT": ("High-Yield Credit", "CR_HY_04", "BB", 8, 2.8, 0.128, 0.00058, 0.0165),
    "B_STRUC_HY": ("Structured Credit", "STRUC_HY_05", "B", 10, 2.2, 0.145, 0.00062, 0.0220),
}

RISK_TIER_POLICY = {
    "Conservative": {
        "max_asset_risk_score": 4,
        "min_credit_rating": "AA",
        "max_single_position_weight": 0.15,
        "max_issuer_weight": 0.18,
        "max_high_yield_weight": 0.0,
        "min_duration": 0.5,
        "max_duration": 4.5,
        "min_cash_reserve_pct": 0.15,
        "max_daily_turnover_pct": 0.15,
    },
    "Moderate": {
        "max_asset_risk_score": 6,
        "min_credit_rating": "BBB",
        "max_single_position_weight": 0.22,
        "max_issuer_weight": 0.25,
        "max_high_yield_weight": 0.05,
        "min_duration": 1.0,
        "max_duration": 6.0,
        "min_cash_reserve_pct": 0.08,
        "max_daily_turnover_pct": 0.22,
    },
    "Aggressive": {
        "max_asset_risk_score": 10,
        "min_credit_rating": "B",
        "max_single_position_weight": 0.28,
        "max_issuer_weight": 0.32,
        "max_high_yield_weight": 0.25,
        "min_duration": 0.5,
        "max_duration": 7.5,
        "min_cash_reserve_pct": 0.04,
        "max_daily_turnover_pct": 0.30,
    },
}


@dataclass
class SimulationConfig:
    num_clients: int = 50
    num_days: int = TRADING_DAYS_TWO_YEARS
    seed: int = 42
    transaction_cost_bps: float = TRANSACTION_COST_BPS
    slippage_bps: float = SLIPPAGE_BPS
    max_reflection_retries: int = 2
    stress_regime: bool = False
    use_mysql: bool = False
    mysql_host: str = "localhost"
    mysql_port: int = 3306
    mysql_user: str = "root"
    mysql_password: str = ""
    mysql_database: str = "yubi_portfolio_sim"
    sqlite_path: str = "portfolio_audit.db"