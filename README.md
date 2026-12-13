A ready-to-use SSE messaging microservice implementation.

Introduction
=

Backend documentation https://laxertu.github.io/eric/docs.html  

REST services rely on FastApi + Uvicorn. gRPC is supported too (see below)

Features:
* channel subscription
* broadcasting
* message deliver to one client
* SSE compliant streaming

Installation
============

**Docker**
=


[Here](https://github.com/laxertu/eric-api/tree/master/docker) you can find a couple of prefabs for redis and api itself

Services exposed are

http://127.0.0.1:5540/ Redis Insights. Host to use when creating dbs has to be "eric-redis-storage", as per service definition
http://127.0.0.1:8000/docs Swagger (REST API, `sse-api`)
127.0.0.1:50051 gRPC server (`grpc-api`)

Choose which API to run, from the docker directory:

    make build-rest && make start-rest    # REST API, eric-rest-service container
    make build-grpc && make start-grpc    # gRPC server, eric-grpc-service container

Both start Redis too; `make stop-rest` / `make stop-grpc` stop them. Images are built from local sources (build
context is the repository root). Each one has its own `.eric-api.env` in its directory.


Pip
=

    pip install eric-api

**Start REST webserver**

    uvicorn eric_api:app


API documentation is available at http://127.0.0.1:8000/docs by default

See correspondant uvicorn configuration https://www.uvicorn.org/deployment/#running-from-the-command-line 

**Start gRPC server**

    eric-grpc

or `python eric_grpc_server.py` from sources. It exposes the same endpoints as the REST API as the `eric_api.EricApi`
gRPC service, defined in [eric_grpc/eric_api.proto](eric_grpc/eric_api.proto). Message payloads and event data are
`google.protobuf.Value` (any JSON value; note that JSON numbers come out as doubles). Errors map to
`INVALID_ARGUMENT` (unknown channel / listener), `NOT_FOUND` and `INTERNAL`.

It listens on `[::]:50051` by default, configurable with

    GRPC_HOST=[host]
    GRPC_PORT=[port]

**gRPC client example**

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

**Bug Tracker**: https://github.com/laxertu/eric-api/issues




Environment setup
=

Configuration file is **/.eric-api.env**


**Logging**

Setup logging level

Activate it by setting .eric-api.env LOGLEVEL variable according to literals supported by python logger, for example:

    LOGLEVEL=DEBUG

**LOGGING_CHANNEL** activates a channel identified by its value that receive broadcasts from logger used in the API. You can enable it
if you want to open a real time SSE alerting service.

    LOGGING_CHANNEL=logging_channel_id

**Redis persistence support**   

Setup it with the following:

    QUEUES_FACTORY=redis

Redis host is configured by  

    REDIS_HOST=[host to use]
    REDIS_PORT=[port]
    REDIS_DB=[db number]

