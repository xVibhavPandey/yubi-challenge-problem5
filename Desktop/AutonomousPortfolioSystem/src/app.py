import streamlit as st
from src.config import SimulationConfig
from src.market_data import generate_market_data
from src.simulation import run_two_year_simulation
from src.audit import verify_zero_breaches, summarize_results
from src.storage import persist_simulation_outputs

st.set_page_config(page_title="Yubi Autonomous Fixed-Income Portfolio System", layout="wide")
st.title("Autonomous Fixed-Income & Mandate Portfolio System")
st.caption("50 Client Accounts · 504 Trading Days (2-Year Horizon) · Credit & Covenant Compliance Engine")

seed = st.sidebar.slider("Simulation Seed", min_value=1, max_value=200, value=42)
stress_mode = st.sidebar.checkbox("Adversarial Spread & Volatility Stress Regime", value=False)
cfg = SimulationConfig(num_clients=50, num_days=504, seed=seed, stress_regime=stress_mode)

prices_df, _ = generate_market_data(
    num_days=cfg.num_days,
    seed=cfg.seed,
    stress_regime=cfg.stress_regime,
)
nav_df, audit_df, accounts = run_two_year_simulation(cfg)
zero_breaches, breaches = verify_zero_breaches(accounts, nav_df, prices_df.iloc[-1].to_dict())
summary_df = summarize_results(nav_df, audit_df)
backend = persist_simulation_outputs(cfg, nav_df, audit_df)

c1, c2, c3, c4 = st.columns(4)
c1.metric("Client Mandates", "50")
c2.metric("Horizon", "504 Days (2 Yrs)")
c3.metric("Compliance Breaches", len(breaches))
c4.metric("Storage Backend", backend)

if zero_breaches:
    st.success(f"Zero-Breach Verification Passed Across {len(nav_df):,} Account-Day Snapshots.")

st.subheader("Mandate Risk Tier Metrics")
st.dataframe(summary_df, use_container_width=True)

selected_client = st.selectbox(
    "Inspect Client Mandate NAV Trajectory",
    options=[f"YUBI-{i:03d}" for i in range(1, 51)],
)
client_nav = nav_df[nav_df["client_id"] == selected_client].set_index("date")["nav"]
st.line_chart(client_nav)

st.subheader("Compliance Audit Ledger")
status_filter = st.multiselect(
    "Filter by Audit Status",
    options=["APPROVED", "ADJUSTED", "BLOCKED", "HOLD"],
    default=["APPROVED", "ADJUSTED", "BLOCKED", "HOLD"],
)
filtered_audit = audit_df[audit_df["status"].isin(status_filter)]
st.dataframe(filtered_audit.tail(200), use_container_width=True)