"""Regression tests for startup schema reconciliation."""
from sqlalchemy import create_engine, inspect, text

from src.db.models import init_db


def test_init_db_adds_email_verification_columns_to_existing_users_table():
    engine = create_engine("sqlite:///:memory:")

    with engine.connect() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE users (
                    id VARCHAR(36) PRIMARY KEY,
                    email VARCHAR(255) NOT NULL UNIQUE,
                    hashed_password VARCHAR(255) NOT NULL,
                    role VARCHAR(5) NOT NULL,
                    is_active BOOLEAN NOT NULL,
                    created_at DATETIME
                )
                """
            )
        )
        conn.commit()

    init_db(engine)

    columns = {column["name"] for column in inspect(engine).get_columns("users")}
    assert "full_name" in columns
    assert "email_verification_token" in columns
    assert "email_verified_at" in columns
