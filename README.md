A ready-to-use SSE messaging microservice implementation.

It exposes [eric-sse](https://laxertu.github.io/eric/docs.html) channels through a REST API (FastApi + Uvicorn) or a
gRPC server.

Features:
* channel subscription
* broadcasting
* message delivery to one client
* SSE compliant streaming
* optional Redis persistence

## Docker

The [docker](https://github.com/laxertu/eric-api/tree/master/docker) directory has ready-made setups for Redis and for
each API. Choose which API to run, from that directory:

    make build-rest && make start-rest    # REST API, eric-rest-service container
    make build-grpc && make start-grpc    # gRPC server, eric-grpc-service container

| Service | Address |
| --- | --- |
| REST API | http://127.0.0.1:8000/docs (Swagger) |
| gRPC server | `127.0.0.1:50051` |
| Redis Insight (optional) | http://127.0.0.1:5540/ |

Both start Redis too, in the `eric-redis-storage` container. `make stop-rest` / `make stop-grpc` stop the API only:
Redis keeps running.

Redis Insight is not started by default. Start it with the command below, and use `eric-redis-storage` as host when
adding the database:

    docker compose --project-directory redis up -d redis-insight

Images are built from local sources (build context is the repository root). Each API has its own `.eric-api.env` in its
directory, copied into the image: build it again after changing it.

## Pip

Requires Python 3.10 or later. Tested up to 3.14.

    pip install eric-api

### REST server

    uvicorn eric_api:app

API documentation is available at http://127.0.0.1:8000/docs by default.

See the corresponding [uvicorn configuration](https://uvicorn.dev/deployment/#running-from-the-command-line).

#### REST client example

```bash
API=http://127.0.0.1:8000

curl -X POST "$API/channel/create?channel_id=news"    # {"channel_id":"news"}
curl -X POST "$API/subscribe?channel_id=news"         # {"listener_id":"..."}
LISTENER=...    # The listener_id returned by subscribe

# To every listener of the channel
curl -X POST "$API/broadcast?channel_id=news" \
     -H 'Content-Type: application/json' -d '{"type": "greeting", "payload": "hello"}'

# To one listener
curl -X POST "$API/dispatch?channel_id=news&listener_id=$LISTENER" \
     -H 'Content-Type: application/json' -d '{"type": "farewell", "payload": "bye"}'

# Streams events until it's interrupted, e.g. with Ctrl+C: first greeting, then farewell
curl -N "$API/stream/news/$LISTENER"

curl -X DELETE "$API/channel/news"
```

Text payloads are streamed as they are, any other payload as JSON.

Without `channel_id`, `/channel/create` generates an id. Unknown channels and listeners get a 400 or, with Redis
persistence, a 404 if the channel isn't found there either. Creating a channel with the id of an existing one gets a 400,
also if it was created by another server sharing the same Redis database.

Deleting a listener, or its channel, ends its stream with an `error` event.

### gRPC server

    eric-grpc

or `python eric_grpc_server.py` from sources. It exposes the same endpoints as the REST API as the `eric_api.EricApi`
gRPC service, defined in [eric_grpc/eric_api.proto](https://github.com/laxertu/eric-api/blob/master/eric_grpc/eric_api.proto). Message payloads and event data are
`google.protobuf.Value` (any JSON value; note that JSON numbers come out as doubles). Errors map to
`INVALID_ARGUMENT` (unknown channel / listener), `NOT_FOUND` and `INTERNAL`.

It listens on `[::]:50051` by default, configurable with

    GRPC_HOST=[host]
    GRPC_PORT=[port]

#### gRPC client example

Client stubs are in the `eric_grpc` package:

```python
import grpc
from google.protobuf import json_format, struct_pb2

from eric_grpc import eric_api_pb2 as pb
from eric_grpc import eric_api_pb2_grpc as pb_grpc

stub = pb_grpc.EricApiStub(grpc.insecure_channel('127.0.0.1:50051'))

channel_id = stub.CreateChannel(pb.CreateChannelRequest()).channel_id
listener_id = stub.Subscribe(pb.ChannelId(channel_id=channel_id)).listener_id

# Payloads are any JSON value
stub.Broadcast(pb.BroadcastRequest(
    channel_id=channel_id,
    msg=pb.Message(type='greeting', payload=json_format.ParseDict({'text': 'hello'}, struct_pb2.Value()))
))
stub.Dispatch(pb.DispatchRequest(
    channel_id=channel_id,
    listener_id=listener_id,
    msg=pb.Message(type='stop', payload=struct_pb2.Value(string_value='bye'))
))

# Stream is a server streaming call: it yields events until it's cancelled
for event in stub.Stream(pb.ListenerRef(channel_id=channel_id, listener_id=listener_id)):
    print(event.event, json_format.MessageToDict(event.data))  # greeting {'text': 'hello'}, then stop bye
    if event.event == 'stop':
        break

stub.DeleteChannel(pb.ChannelId(channel_id=channel_id))
```

Errors are raised as `grpc.RpcError`, with the status code in `e.code()`.

After editing the proto, regenerate the stubs with (grpcio-tools is a dev dependency)

    python -m grpc_tools.protoc -I. --python_out=. --pyi_out=. --grpc_python_out=. eric_grpc/eric_api.proto

## Configuration

Both servers read a `.eric-api.env` file in the directory they are started from. All settings are optional, and
environment variables with the same names take precedence over the file.

**Logging**

`LOGLEVEL` is one of the level names of Python's logging module, `INFO` by default:

    LOGLEVEL=DEBUG

`LOGGING_CHANNEL` creates a channel with the given id, that receives the API's logs as broadcasts. Enable it if you want
a real time SSE alerting service:

    LOGGING_CHANNEL=logging_channel_id

**Redis persistence**

By default, channels and messages are kept in memory and lost when the server stops. To keep them in Redis:

    QUEUES_FACTORY=redis

The connection is configured by the following, shown with their default values:

    REDIS_HOST=127.0.0.1
    REDIS_PORT=6379
    REDIS_DB=0

Several servers, REST or gRPC, can share the same database: messages sent through one of them reach the listeners added
through any other, and requests get the same answer from all of them. With two exceptions, when a listener or its channel
is deleted through another server:

* messages dispatched to it may get a 200 and be lost;
* its open stream doesn't end at once, only when its server uses the channel again, e.g. for a broadcast.

If Redis doesn't answer in 5 seconds, requests that need it get a 500, or `INTERNAL` in gRPC. A message sent by one of
them may have been delivered or not.

**Upgrading from a version before 2.4 with Redis:** stop all the servers that share a database, upgrade them, and start them
again. Newer servers don't see the listeners that an older one adds meanwhile, and their messages are lost without an
error. Stored channels and messages are kept.

## Bug tracker

https://github.com/laxertu/eric-api/issues
