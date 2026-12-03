"""Tests run against a real PostgreSQL: one database per service, emptied per test."""
import os

import psycopg
import pytest

PG = os.environ.get("TEST_PG", "postgres:test@127.0.0.1:55432")


@pytest.fixture(scope="session")
def pg_url():
    made = {}

    def url(name):
        if name not in made:
            with psycopg.connect(f"postgresql://{PG}/postgres", autocommit=True) as c:
                c.execute(f'DROP DATABASE IF EXISTS "test_{name}" WITH (FORCE)')
                c.execute(f'CREATE DATABASE "test_{name}"')
            made[name] = f"postgresql+psycopg://{PG}/test_{name}"
        return made[name]

    return url
