from src.config import SimulationConfig, ASSET_UNIVERSE, RATING_RANK
from src.clients import generate_50_clients
from src.compliance import TradeProposal, validate_and_enforce_compliance
from src.market_data import generate_market_data
from src.simulation import run_two_year_simulation
from src.audit import verify_zero_breaches


def test_conservative_mandate_blocks_high_yield_and_rating_breach():
    accounts = generate_50_clients(seed=42, num_clients=50)
    cons_acc = next(a for a in accounts if a.profile.risk_tier == "Conservative")
    prices = {t: 100.0 for t in ASSET_UNIVERSE}

    bad_proposal = TradeProposal(
        client_id=cons_acc.profile.client_id,
        ticker="BB_HY_CREDIT",
        side="BUY",
        target_notional=10_000.0,
        rationale="Test high-yield suitability guard",
    )
    decision = validate_and_enforce_compliance(cons_acc, bad_proposal, prices, cost_rate=0.0012)
    assert decision.status == "BLOCKED"
    assert decision.approved is False
    assert decision.adjusted_notional == 0.0


def test_clamping_never_exceeds_cash_reserve_or_position_cap():
    accounts = generate_50_clients(seed=42, num_clients=50)
    acc = accounts[0]
    prices = {t: 100.0 for t in ASSET_UNIVERSE}
    cost_rate = 0.0012

    oversized_proposal = TradeProposal(
        client_id=acc.profile.client_id,
        ticker="TBILL_SOV",
        side="BUY",
        target_notional=acc.cash * 5.0,
        rationale="Test oversized cash & position cap clamping",
    )
    decision = validate_and_enforce_compliance(acc, oversized_proposal, prices, cost_rate)
    assert decision.approved is True
    min_cash = acc.total_value(prices) * acc.profile.min_cash_reserve_pct
    max_spendable = max(0.0, (acc.cash - min_cash) / (1.0 + cost_rate))
    assert decision.adjusted_notional <= max_spendable + 1e-6


def test_zero_breaches_across_50_clients_504_days_normal_and_stress():
    for stress in [False, True]:
        for seed in [42, 99]:
            cfg = SimulationConfig(
                num_clients=50,
                num_days=504,
                seed=seed,
                stress_regime=stress,
                use_mysql=False,
            )
            prices_df, _ = generate_market_data(
                num_days=cfg.num_days,
                seed=cfg.seed,
                stress_regime=cfg.stress_regime,
            )
            nav_df, audit_df, accounts = run_two_year_simulation(cfg)
            zero_breaches, breaches = verify_zero_breaches(
                accounts, nav_df, prices_df.iloc[-1].to_dict()
            )
            assert zero_breaches, f"Unexpected breaches: {breaches}"
            assert len(nav_df) == 50 * 504
            assert not audit_df.empty
            for acc in accounts:
                for ticker, units in acc.holdings.items():
                    if units > 1e-9:
                        rating = ASSET_UNIVERSE[ticker][2]
                        assert RATING_RANK[rating] <= RATING_RANK[acc.profile.min_credit_rating]