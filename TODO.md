# TODO

## `docker/redis`: redis.conf is not applied

`redis.Dockerfile` copies `redis.conf` to `/usr/local/etc/redis/redis.conf`, but the container runs plain
`redis-server`, so Redis runs with its defaults (e.g. `bind *`, `protected-mode no`).

Before applying it (e.g. `CMD ["redis-server", "/usr/local/etc/redis/redis.conf"]`), fix it for Docker:
`bind 127.0.0.1 -::1` would make Redis unreachable from the host and from `eric-rest-service` and `eric-grpc-service`.

eric-redis-queues Pub/Sub wake-ups rely on `client-output-buffer-limit pubsub`: the file's value
(`32mb 8mb 60`) is the same as the default.

## Shared Redis with eric-redis-queues tests

The local `eric-redis-storage` container is also used for eric-redis-queues tests (db 15) and e2e (db 14); eric-api uses db 0.
A test of eric-redis-queues kills connections named `eric-redis-queues:notifier`: a running `eric-rest-service` or `eric-grpc-service` on a
Pub/Sub version would be disconnected briefly and reconnect by itself.

## Python 3.12 to 3.14 support (2.3.0)

Needs eric-redis-queues 3.1.3 on PyPI first, see its `TODO.md`. Nothing in the code requires `<3.12`: on 2026-12-13 the
REST and gRPC end to end scripts passed on 3.12, 3.13 and 3.14, in memory and with Redis, with the limit removed.

- `pyproject.toml`: `requires-python = ">=3.10"` and `eric-redis-queues (>=3.1.3,<3.2)`.
- Update `poetry.lock`.
- Add 3.12, 3.13 and 3.14 to `.github/workflows/tests.yml`.
- README: "Requires Python 3.10 or 3.11".
- Then, in the eric repository, the README says that both packages work "on Python 3.10 and 3.11".
