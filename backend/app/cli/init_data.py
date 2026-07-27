from app.cli.bootstrap_admin import main as bootstrap_admin
from app.db.migrations import migrate_schema
from app.db.models import Base
from app.db.session import SessionLocal, engine
from app.services.agent_config_service import ensure_builtin_agents
from app.services.config_service import seed_default_llm_configs


def main() -> None:
    Base.metadata.create_all(bind=engine)
    migrate_schema()
    bootstrap_admin()
    db = SessionLocal()
    try:
        ensure_builtin_agents(db)
        seed_default_llm_configs(db)
    finally:
        db.close()


if __name__ == "__main__":
    main()
