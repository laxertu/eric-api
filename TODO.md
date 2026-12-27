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

## Notifications between servers

With Redis, a server doesn't know at once that another one deleted a listener or a channel. Until it uses the channel again:

- the open stream of a deleted listener stays open;
- messages dispatched to it get a 200, and are lost. They also stay in Redis, see eric-redis-queues `TODO.md`.

Do it before users and permissions: deleting a listener has to cut its stream. Design proposed on 2026-12-27, not decided:

- **Redis Pub/Sub (recommended).** After a deletion, the server publishes the channel id, and those that know the channel call
  `_get_channel`. Receiving it twice does no harm. It costs a round trip per deletion, a Redis connection per server and a
  background task in both servers, REST and gRPC.
    - Pub/Sub doesn't keep messages: after reconnecting, a server has to refresh the channels that have open streams.
    - Pub/Sub ignores database numbers: put `REDIS_DB` in the topic name.
- **Check the channels with open streams every 5 seconds (simplest).** No reconnections to handle, but streams end later,
  it costs 2 round trips per channel each time, and dispatches to deleted listeners are still lost.

With Pub/Sub too, a message sent just before the notification arrives can be lost.

## Release 2.5.0

Not released yet: same answers from all the servers, and deleting a channel ends its streams (#15).

## Performance

- **While Redis hangs, requests fail one after the other.** Work on channels runs in one thread, and each request waits for its
  own timeout: three broadcasts at once failed after 5, 10 and 15 seconds. Logs of `LOGGING_CHANNEL` wait in the same queue,
  that has no limit. Fail at once if Redis has just timed out (circuit breaker).
- **`GET /` makes 2 round trips per channel**: 84 ms with 20 channels and 1 ms of latency. repollo calls it every 5 seconds.
- **Opening a stream, or deleting a listener, reads the ids of all the listeners of the channel**: with 300 and 1 ms of latency,
  13 and 23 ms.
- Dispatches with a local Redis are about 8% slower than before #13, see eric-redis-queues `TODO.md`.

## Pending

- **Users and permissions**, designed and paused on 2026-12-27. Off by default. Login with user id and password, bearer
  tokens. Channels and listeners belong to their creator: only the creator and admins delete them, and the creator of a
  channel can also delete its listeners. Clients get a message before their stream is deleted. Users are stored behind a
  repository, MongoDB the first one.
- **Messages have no id**, neither in `MessageDto` nor in the proto. Clients need one to discard repeated messages, and
  deduplication in eric would need it too.
- **Errors of Redis get a 500 "Unknown error"**: a 503 (`UNAVAILABLE` in gRPC) would tell clients that they can try later.
