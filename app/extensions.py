from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, scoped_session, sessionmaker

Base = declarative_base()
db_session = scoped_session(sessionmaker(autocommit=False, autoflush=False))


def init_db(database_url: str):
    if database_url.startswith("sqlite:///") and database_url != "sqlite:///:memory:":
        sqlite_path = database_url.removeprefix("sqlite:///")
        db_file = Path(sqlite_path)
        if not db_file.is_absolute():
            db_file = Path.cwd() / db_file
        db_file.parent.mkdir(parents=True, exist_ok=True)

    connect_args = {"check_same_thread": False} if database_url.startswith(
        "sqlite") else {}
    engine = create_engine(
        database_url, connect_args=connect_args, pool_pre_ping=True, echo=True)
    db_session.configure(bind=engine)
    return engine
