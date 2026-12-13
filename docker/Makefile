# Choose the API to run: make start-rest (REST, port 8000) or make start-grpc (gRPC, port 50051)
.PHONY: build-redis build-rest build-grpc start-redis start-rest start-grpc stop-rest stop-grpc

build-redis:
	docker compose --project-directory redis build

build-rest: build-redis
	docker compose --project-directory sse-api build

build-grpc: build-redis
	docker compose --project-directory grpc-api build

start-redis:
	docker compose --project-directory redis up -d eric-redis-storage

start-rest: start-redis
	docker compose --project-directory sse-api up -d

start-grpc: start-redis
	docker compose --project-directory grpc-api up -d

stop-rest:
	docker compose --project-directory sse-api stop

stop-grpc:
	docker compose --project-directory grpc-api stop
