from core.config import Settings


def test_database_url_uses_psycopg_driver():
    for given in ("postgres://u:p@h:5432/db", "postgresql://u:p@h:5432/db", " postgresql://u:p@h:5432/db "):
        assert Settings(DATABASE_URL=given).DATABASE_URL == "postgresql+psycopg://u:p@h:5432/db"
    assert Settings(DATABASE_URL="postgresql+psycopg://u:p@h/db").DATABASE_URL == "postgresql+psycopg://u:p@h/db"
