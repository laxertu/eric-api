"""
gRPC server exposing the same endpoints as the REST API (eric_api.py).

Service definition: eric_grpc/eric_api.proto. Regenerate stubs after changing it with:

    python -m grpc_tools.protoc -I. --python_out=. --pyi_out=. --grpc_python_out=. eric_grpc/eric_api.proto

Run with:

    python eric_grpc_server.py

Listens on GRPC_HOST:GRPC_PORT ([::]:50051 by default). Same .eric-api.env configuration as the REST API applies.
"""
import asyncio
import functools
import traceback
from os import getenv

import grpc
from google.protobuf import empty_pb2, json_format, struct_pb2

from eric_sse.exception import InvalidChannelException, InvalidConnectionException, ItemNotFound
from eric_sse.message import Message

# Importing eric_api sets up Redis persistence and the logging channel according to .eric-api.env
from eric_api import (
    channel_container,
    channel_repository,
    get_channel,
    get_connection,
    logger,
    new_channel,
    refresh_channels,
)
from eric_grpc import eric_api_pb2 as pb
from eric_grpc import eric_api_pb2_grpc as pb_grpc


def to_value(data) -> struct_pb2.Value:
    return json_format.ParseDict(data, struct_pb2.Value())


def to_message(msg: pb.Message) -> Message:
    payload = json_format.MessageToDict(msg.payload) if msg.HasField('payload') else None
    return Message(msg_type=msg.type, msg_payload=payload)


def to_event(event: dict) -> pb.Event:
    result = pb.Event(event=event['event'], retry=event['retry'], data=to_value(event['data']))
    if event.get('id') is not None:
        result.id = str(event['id'])
    return result


async def abort_on_error(context: grpc.aio.ServicerContext, method_name: str, exc: Exception):
    """Maps errors as REST API exception handlers do"""
    if isinstance(exc, (InvalidChannelException, InvalidConnectionException)):
        await context.abort(grpc.StatusCode.INVALID_ARGUMENT, repr(exc))
    if isinstance(exc, ItemNotFound):
        logger.error(f"Item not found {exc}")
        await context.abort(grpc.StatusCode.NOT_FOUND, repr(exc))
    logger.error(f"{method_name}\n{exc}\n{traceback.format_exc()}")
    await context.abort(grpc.StatusCode.INTERNAL, "Unknown error")


def handle_errors(method):
    @functools.wraps(method)
    async def wrapper(self, request, context: grpc.aio.ServicerContext):
        try:
            return await method(self, request, context)
        except Exception as exc:
            await abort_on_error(context, method.__name__, exc)

    return wrapper


class EricApiServicer(pb_grpc.EricApiServicer):

    @handle_errors
    async def GetChannels(self, request, context):
        refresh_channels()
        return pb.ChannelIds(channel_ids=list(channel_container.get_all_ids()))

    @handle_errors
    async def CreateChannel(self, request: pb.CreateChannelRequest, context):
        channel_id = request.channel_id if request.HasField('channel_id') else None
        created_channel = new_channel(channel_id)
        channel_container.register(created_channel)

        if channel_repository is not None:
            channel_repository.persist(created_channel)
        return pb.ChannelId(channel_id=created_channel.id)

    @handle_errors
    async def Subscribe(self, request: pb.ChannelId, context):
        my_channel = get_channel(request.channel_id)
        connection = my_channel.add_connection()
        if channel_repository is not None:
            channel_repository.persist(my_channel)
        return pb.ListenerId(listener_id=connection.id)

    @handle_errors
    async def Broadcast(self, request: pb.BroadcastRequest, context):
        get_channel(request.channel_id).broadcast(to_message(request.msg))
        return empty_pb2.Empty()

    @handle_errors
    async def Dispatch(self, request: pb.DispatchRequest, context):
        get_channel(request.channel_id).dispatch(request.listener_id, to_message(request.msg))
        return empty_pb2.Empty()

    async def Stream(self, request: pb.ListenerRef, context):
        try:
            get_connection(request.channel_id, request.listener_id)
            # message_stream starts the listener itself
            async for event in get_channel(request.channel_id).message_stream(request.listener_id):
                yield to_event(event)
        except Exception as exc:
            await abort_on_error(context, 'Stream', exc)

    @handle_errors
    async def DeleteListener(self, request: pb.ListenerRef, context):
        channel_object = get_channel(request.channel_id)
        channel_object.remove_connection(request.listener_id)
        if channel_repository is not None:
            channel_repository.persist(channel_object)
        return empty_pb2.Empty()

    @handle_errors
    async def DeleteChannel(self, request: pb.ChannelId, context):
        if channel_repository is not None:
            channel_repository.delete(request.channel_id)
        channel_container.rm(request.channel_id)
        return empty_pb2.Empty()

    @handle_errors
    async def GetState(self, request, context):
        refresh_channels()
        state = pb.State()
        for channel_id in channel_container.get_all_ids():
            state.channels[channel_id].listener_ids.extend(
                c.id for c in channel_container.get(channel_id).get_connections()
            )
        return state


async def serve():
    address = f'{getenv("GRPC_HOST", "[::]")}:{getenv("GRPC_PORT", "50051")}'
    server = grpc.aio.server()
    pb_grpc.add_EricApiServicer_to_server(EricApiServicer(), server)
    server.add_insecure_port(address)
    await server.start()
    logger.info(f'gRPC server listening on {address}')
    try:
        await server.wait_for_termination()
    finally:
        await server.stop(grace=5)


def main():
    asyncio.run(serve())


if __name__ == '__main__':
    main()
