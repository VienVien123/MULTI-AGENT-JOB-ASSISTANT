from backend.database.db import engine, Base
from backend.database import models  # noqa: F401 — import để register models

def init_db():
    Base.metadata.create_all(bind=engine)
    print("[DB] Tables created / verified.")
