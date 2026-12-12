# Build context is the repository root (see compose.yml): the package is installed from local sources
FROM python:3.11
RUN pip install --upgrade pip
COPY pyproject.toml README.md LICENSE eric_api.py eric_grpc_server.py /src/
COPY eric_grpc /src/eric_grpc
COPY eric_api_core /src/eric_api_core
RUN pip install /src && rm -rf /src
COPY docker/grpc-api/.eric-api.env .
EXPOSE 50051
CMD ["eric-grpc"]
