import pytest
from sqlalchemy.orm import Session
from astropaperhub.db import engine


@pytest.fixture
def session():
    # Each test rolls back its own transaction, including commits via the API.
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
            yield session
        transaction.rollback()
