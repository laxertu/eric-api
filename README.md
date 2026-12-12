A ready-to-use SSE messaging microservice implementation.

Introduction
=

Backend documentation https://laxertu.github.io/eric/docs.html  
REST services rely on FastApi + Uvicorn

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

http://127.0.0.1:5540/ Redis Insights. Host to use when creating dbs have to be "redis", as per service definition
http://127.0.0.1:8000/docs Swagger (REST API, `sse-api`)
127.0.0.1:50051 gRPC server (`grpc-api`)

Choose which API to run, from the docker directory:

    make build-rest && make start-rest    # REST API, sse-microservice container
    make build-grpc && make start-grpc    # gRPC server, grpc-microservice container

Both start Redis too; `make stop-rest` / `make stop-grpc` stop them. Images are built from local sources (build
context is the repository root). Each one has its own `.eric-api.env` in its directory.


Pip
=

    pip install eric-api

**Start webserver**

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

Client stubs are in the `eric_grpc` package. After editing the proto, regenerate them with (grpcio-tools is a dev dependency)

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

