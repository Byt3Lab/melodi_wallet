from __future__ import annotations

from core.db.partitioning import ensure_partitioned_table_pg, is_postgresql_session
from modules.melodi_wallet.config import WalletTables


def build_wallet_transactions_pg_ddl() -> str:
    wallets_table = WalletTables.WALLETS
    return f"""
CREATE TABLE IF NOT EXISTS {{schema}}.{{table}} (
    id SERIAL NOT NULL,
    wallet_id INTEGER NOT NULL REFERENCES {{schema}}.{wallets_table}(id),
    type VARCHAR(50) NOT NULL,
    direction VARCHAR(50) NOT NULL,
    amount NUMERIC(18, 2) NOT NULL,
    currency_code VARCHAR(10) NOT NULL,
    status VARCHAR(50) NOT NULL DEFAULT 'PENDING',
    reference VARCHAR(100) NOT NULL,
    description VARCHAR(255),
    created_by VARCHAR(100),
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP NOT NULL DEFAULT NOW(),
    PRIMARY KEY (id, created_at),
    UNIQUE (reference, created_at)
) PARTITION BY RANGE (created_at)
"""


WALLET_TRANSACTIONS_PG_INDEXES = [
    "CREATE INDEX IF NOT EXISTS ix_{table}_wallet_id ON {schema}.{table} (wallet_id)",
    "CREATE INDEX IF NOT EXISTS ix_{table}_created_at ON {schema}.{table} (created_at)",
    "CREATE INDEX IF NOT EXISTS idx_tx_wallet_created ON {schema}.{table} (wallet_id, created_at)",
    "CREATE INDEX IF NOT EXISTS idx_tx_wallet_status ON {schema}.{table} (wallet_id, status)",
]


async def migrate(options: dict) -> bool:
    migration = options.get("migration")
    session = getattr(migration, "current_session", None)
    if not is_postgresql_session(session):
        return True
    await ensure_partitioned_table_pg(
        session,
        WalletTables.TRANSACTIONS,
        build_wallet_transactions_pg_ddl(),
        serial_column="id",
        index_sqls=WALLET_TRANSACTIONS_PG_INDEXES,
        drop_incoming_fks=True,
    )
    return True
