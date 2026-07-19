from app.cli.bootstrap_admin import main as bootstrap_admin
from app.db.models import Base
from app.db.session import SessionLocal, engine
from app.services.agent_config_service import ensure_default_agent


def main() -> None:
    Base.metadata.create_all(bind=engine)
    bootstrap_admin()
    db = SessionLocal()
    try:
        ensure_default_agent(db)
    finally:
        db.close()


if __name__ == "__main__":
    main()
