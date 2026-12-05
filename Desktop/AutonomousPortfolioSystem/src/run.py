from src.config import SimulationConfig
from src.market_data import generate_market_data
from src.simulation import run_two_year_simulation
from src.audit import verify_zero_breaches, summarize_results
from src.storage import persist_simulation_outputs


def main():
    cfg = SimulationConfig(num_clients=50, num_days=504, seed=42)
    prices_df, _ = generate_market_data(
        num_days=cfg.num_days,
        seed=cfg.seed,
        stress_regime=cfg.stress_regime,
    )
    nav_df, audit_df, accounts = run_two_year_simulation(cfg)

    final_prices = prices_df.iloc[-1].to_dict()
    zero_breaches, breaches = verify_zero_breaches(accounts, nav_df, final_prices)
    summary_df = summarize_results(nav_df, audit_df)
    backend = persist_simulation_outputs(cfg, nav_df, audit_df)

    print("=== YUBI FIXED-INCOME & MANDATE PORTFOLIO SIMULATION (50 ACCOUNTS · 2 YRS) ===")
    print(f"Persistence Backend: {backend}")
    print(f"Compliance Breaches: {len(breaches)} (Zero Breaches: {zero_breaches})")
    if breaches:
        for b in breaches:
            print("  BREACH:", b)

    print("\n=== PERFORMANCE & COMPLIANCE SUMMARY BY MANDATE TIER ===")
    print(summary_df.to_string(index=False))

    print("\n=== AUDIT LOG SAMPLE (FIRST 10) ===")
    print(audit_df.head(10).to_string(index=False))


if __name__ == "__main__":
    main()