import logging
import os
import time
import uuid
from contextlib import asynccontextmanager
from typing import Annotated, Literal

import psycopg
from fastapi import Cookie, FastAPI, Request, Response
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from psycopg_pool import ConnectionPool
from pydantic import BaseModel

from vote_back.observability import configure_logging, configure_tracing

log = logging.getLogger("vote_back")

VOTER_COOKIE = "voter_id"
ONE_YEAR = 365 * 24 * 3600
PROBE_PATHS = {"/healthz", "/readyz", "/metrics"}

VOTES = Counter("vote_votes_total", "Accepted votes, including changed ones", ["choice"])
LATENCY = Histogram(
    "http_request_duration_seconds", "Request duration", ["method", "route", "status"]
)


class Vote(BaseModel):
    choice: Literal["dog", "cat"]


class Results(BaseModel):
    dog: int
    cat: int


def parse_voter(value: str | None) -> uuid.UUID:
    """Anything that is not one of our ids counts as a new voter."""
    try:
        return uuid.UUID(value or "")
    except ValueError:
        return uuid.uuid4()


def read_results(conn: psycopg.Connection) -> Results:
    rows = conn.execute("SELECT choice, count(*) FROM votes GROUP BY choice").fetchall()
    counts = dict(rows)
    return Results(dog=counts.get("dog", 0), cat=counts.get("cat", 0))


def create_app(database_url: str, cookie_secure: bool = True) -> FastAPI:
    pool = ConnectionPool(
        database_url,
        min_size=1,
        max_size=5,
        timeout=3,
        open=False,
        check=ConnectionPool.check_connection,
        kwargs={"connect_timeout": 3},
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        # Start without waiting for the database: readiness reports it instead.
        pool.open(wait=False)
        yield
        pool.close()

    app = FastAPI(title="vote-back", lifespan=lifespan)

    @app.middleware("http")
    async def observe(request: Request, call_next):
        started = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            return response
        finally:
            path = request.url.path
            if path not in PROBE_PATHS:
                elapsed = time.perf_counter() - started
                route = getattr(request.scope.get("route"), "path", "unmatched")
                LATENCY.labels(request.method, route, status).observe(elapsed)
                fields = {
                    "method": request.method,
                    "path": path,
                    "status": status,
                    "duration_ms": round(elapsed * 1000, 1),
                }
                log.info("request", extra={"fields": fields})

    @app.exception_handler(psycopg.OperationalError)
    def database_unavailable(_: Request, exc: psycopg.OperationalError):
        log.error("database unavailable: %s", type(exc).__name__)
        return JSONResponse({"detail": "database unavailable"}, status_code=503)

    @app.get("/healthz")
    def healthz():
        return {"status": "ok"}

    @app.get("/readyz")
    def readyz():
        with pool.connection() as conn:
            conn.execute("SELECT 1 FROM votes LIMIT 1")
        return {"status": "ready"}

    @app.get("/metrics")
    def metrics():
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    @app.get("/api/results")
    def results() -> Results:
        with pool.connection() as conn:
            return read_results(conn)

    @app.post("/api/votes")
    def vote(
        body: Vote,
        response: Response,
        voter_id: Annotated[str | None, Cookie(alias=VOTER_COOKIE)] = None,
    ) -> Results:
        voter = parse_voter(voter_id)
        with pool.connection() as conn:
            conn.execute(
                """
                INSERT INTO votes (voter_id, choice) VALUES (%s, %s)
                ON CONFLICT (voter_id)
                DO UPDATE SET choice = EXCLUDED.choice, updated_at = now()
                """,
                (voter, body.choice),
            )
            current = read_results(conn)
        VOTES.labels(body.choice).inc()
        response.set_cookie(
            VOTER_COOKIE,
            str(voter),
            max_age=ONE_YEAR,
            httponly=True,
            samesite="lax",
            secure=cookie_secure,
        )
        return current

    configure_tracing(app)
    return app


def app_from_env() -> FastAPI:
    configure_logging()
    return create_app(
        os.environ["DATABASE_URL"],
        cookie_secure=os.environ.get("COOKIE_SECURE", "true").lower() != "false",
    )
