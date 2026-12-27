# app: dog vs cat

A small voting app used to exercise the DevOps lab end to end.

| Directory | What it is |
|---|---|
| `front/` | React page served by nginx |
| `back/` | FastAPI service, Alembic migrations |

One browser has one vote, tracked with a cookie. Voting again changes the vote.

## Run it on your machine

```bash
docker compose up -d --build   # http://127.0.0.1:7112
docker compose logs -f back
docker compose down            # add -v to delete the votes too
```

Set `VOTE_PORT` to use another port. Behind a TLS-inspecting proxy, set
`CA_BUNDLE` to the path of your CA bundle first.

These images stay on your machine. The clusters accept only images that the
pipeline signed.

## Run the checks

```bash
# back: needs an empty PostgreSQL
docker run -d --rm --name vote-db -e POSTGRES_PASSWORD=test -p 127.0.0.1:55440:5432 postgres:18-alpine
cd back
TEST_DATABASE_URL=postgresql://postgres:test@127.0.0.1:55440/postgres uv run pytest

# front
cd front && npm ci && npm test && npm run build
```

Behind a TLS-inspecting proxy, build the images with
`docker build --secret id=ca,src=<ca-bundle.pem> back`.

## Delivery

A pull request runs the tests and scans. A merge to `main` pushes signed images
to GHCR, tagged `sha-<commit>`. Deployment is decided in the `gitops` repo.

Migrations run before the new version starts, while the old one still serves
traffic, so each one must keep working with the previous release.
