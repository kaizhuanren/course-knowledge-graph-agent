from sqlalchemy import inspect, text

from app.db.session import engine


MIGRATIONS = {
    "agent_configs": {
        "agent_type": "VARCHAR(32) NOT NULL DEFAULT 'build'",
        "is_builtin": "BOOLEAN NOT NULL DEFAULT 1",
    },
    "document_chunks": {
        "element_id": "INTEGER",
    },
    "evidence_links": {
        "element_id": "INTEGER",
        "asset_id": "INTEGER",
    },
}


def migrate_schema() -> None:
    """Apply additive SQLite-safe migrations without deleting existing data."""
    if engine.dialect.name != "sqlite":
        return
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    with engine.begin() as connection:
        connection.execute(
            text(
                "CREATE TABLE IF NOT EXISTS schema_migrations "
                "(version VARCHAR(64) PRIMARY KEY, applied_at DATETIME DEFAULT CURRENT_TIMESTAMP)"
            )
        )
        for table_name, columns in MIGRATIONS.items():
            if table_name not in existing_tables:
                continue
            existing_columns = {item["name"] for item in inspector.get_columns(table_name)}
            for column_name, definition in columns.items():
                if column_name in existing_columns:
                    continue
                connection.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {definition}"))
        connection.execute(
            text(
                "INSERT OR IGNORE INTO schema_migrations(version) "
                "VALUES ('20260719_document_elements')"
            )
        )
        connection.execute(
            text(
                "INSERT OR IGNORE INTO schema_migrations(version) "
                "VALUES ('20260727_agent_types')"
            )
        )
