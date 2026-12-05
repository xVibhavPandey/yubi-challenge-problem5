import sqlite3
import pandas as pd
from src.config import SimulationConfig

try:
    import mysql.connector
    HAS_MYSQL = True
except ImportError:
    HAS_MYSQL = False


def persist_simulation_outputs(
    cfg: SimulationConfig,
    nav_df: pd.DataFrame,
    audit_df: pd.DataFrame,
) -> str:
    """Persist NAV snapshots and compliance audit logs to MySQL when enabled, else SQLite."""
    if cfg.use_mysql and HAS_MYSQL:
        try:
            conn = mysql.connector.connect(
                host=cfg.mysql_host,
                port=cfg.mysql_port,
                user=cfg.mysql_user,
                password=cfg.mysql_password,
            )
            cursor = conn.cursor()
            cursor.execute(f"CREATE DATABASE IF NOT EXISTS `{cfg.mysql_database}`")
            cursor.execute(f"USE `{cfg.mysql_database}`")

            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS portfolio_nav_snapshots (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    sim_date VARCHAR(20),
                    client_id VARCHAR(20),
                    risk_tier VARCHAR(20),
                    nav DOUBLE,
                    cash DOUBLE,
                    duration_yrs DOUBLE,
                    drawdown DOUBLE
                )
                """
            )
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS compliance_audit_ledger (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    sim_date VARCHAR(20),
                    client_id VARCHAR(20),
                    risk_tier VARCHAR(20),
                    ticker VARCHAR(32),
                    side VARCHAR(10),
                    status VARCHAR(16),
                    proposed_notional DOUBLE,
                    approved_notional DOUBLE,
                    retries INT,
                    action_summary TEXT,
                    notes TEXT
                )
                """
            )
            cursor.execute("TRUNCATE TABLE portfolio_nav_snapshots")
            cursor.execute("TRUNCATE TABLE compliance_audit_ledger")

            nav_rows = [
                (
                    r["date"],
                    r["client_id"],
                    r["risk_tier"],
                    float(r["nav"]),
                    float(r["cash"]),
                    float(r["duration_yrs"]),
                    float(r["drawdown"]),
                )
                for _, r in nav_df.iterrows()
            ]
            cursor.executemany(
                """
                INSERT INTO portfolio_nav_snapshots
                (sim_date, client_id, risk_tier, nav, cash, duration_yrs, drawdown)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                nav_rows,
            )

            audit_rows = [
                (
                    r["date"],
                    r["client_id"],
                    r["risk_tier"],
                    str(r["proposed_ticker"] or ""),
                    str(r["side"] or ""),
                    str(r["status"]),
                    float(r["proposed_notional"]),
                    float(r["approved_notional"]),
                    int(r["retries"]),
                    str(r["action"]),
                    str(r["notes"]),
                )
                for _, r in audit_df.iterrows()
            ]
            cursor.executemany(
                """
                INSERT INTO compliance_audit_ledger
                (sim_date, client_id, risk_tier, ticker, side, status, proposed_notional, approved_notional, retries, action_summary, notes)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                audit_rows,
            )
            conn.commit()
            cursor.close()
            conn.close()
            return f"MySQL ({cfg.mysql_database})"
        except Exception:
            pass

    conn = sqlite3.connect(cfg.sqlite_path)
    nav_df.to_sql("portfolio_nav_snapshots", conn, if_exists="replace", index=False)
    audit_df.to_sql("compliance_audit_ledger", conn, if_exists="replace", index=False)
    conn.close()
    return f"SQLite ({cfg.sqlite_path})"