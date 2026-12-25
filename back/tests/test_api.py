"""These run against a real PostgreSQL: set TEST_DATABASE_URL to an empty database."""

import json
import logging
import os
import pathlib

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from vote_back.main import create_app
from vote_back.observability import JsonFormatter

URL = os.environ["TEST_DATABASE_URL"]
ALEMBIC_INI = pathlib.Path(__file__).parent.parent / "alembic.ini"


@pytest.fixture(scope="session", autouse=True)
def schema():
    os.environ["DATABASE_URL"] = URL
    config = Config(str(ALEMBIC_INI))
    command.upgrade(config, "head")
    yield
    command.downgrade(config, "base")


@pytest.fixture
def app():
    with psycopg.connect(URL) as conn:
        conn.execute("TRUNCATE votes")
    return create_app(URL, cookie_secure=False)


@pytest.fixture
def client(app):
    with TestClient(app) as client:
        yield client


def vote(client, choice):
    return client.post("/api/votes", json={"choice": choice})


def test_starts_empty(client):
    assert client.get("/api/results").json() == {"dog": 0, "cat": 0}


def test_voting_again_changes_the_vote(client):
    assert vote(client, "dog").json() == {"dog": 1, "cat": 0}
    assert vote(client, "dog").json() == {"dog": 1, "cat": 0}
    assert vote(client, "cat").json() == {"dog": 0, "cat": 1}


def test_each_browser_counts_once(client):
    vote(client, "dog")
    client.cookies.clear()
    assert vote(client, "dog").json() == {"dog": 2, "cat": 0}


def test_unknown_choice_is_rejected(client):
    assert vote(client, "hamster").status_code == 422
    assert client.get("/api/results").json() == {"dog": 0, "cat": 0}


def test_forged_cookie_becomes_a_new_voter(client):
    client.cookies.set("voter_id", "not-a-uuid")
    response = vote(client, "cat")
    assert response.status_code == 200
    assert "not-a-uuid" not in response.headers["set-cookie"]


def test_cookie_flags(client):
    header = vote(client, "dog").headers["set-cookie"].lower()
    assert "httponly" in header and "samesite=lax" in header


def test_ready_when_the_database_answers(client):
    assert client.get("/readyz").status_code == 200


def test_metrics_count_votes(client):
    vote(client, "dog")
    assert 'vote_votes_total{choice="dog"}' in client.get("/metrics").text


def test_database_outage_keeps_the_process_alive():
    app = create_app("postgresql://nobody@127.0.0.1:1/none")
    with TestClient(app) as client:
        assert client.get("/healthz").status_code == 200
        assert client.get("/readyz").status_code == 503
        assert client.get("/api/results").status_code == 503


def test_logs_are_json():
    record = logging.LogRecord("t", logging.INFO, "", 0, "hello %s", ("world",), None)
    record.fields = {"status": 200}
    entry = json.loads(JsonFormatter().format(record))
    assert entry["message"] == "hello world" and entry["status"] == 200
