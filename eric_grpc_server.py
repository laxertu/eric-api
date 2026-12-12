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

from eric_api_core import channels
from eric_api_core.bootstrap import bootstrap
from eric_api_core.logging import logger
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
        return pb.ChannelIds(channel_ids=channels.get_channel_ids())

    @handle_errors
    async def CreateChannel(self, request: pb.CreateChannelRequest, context):
        channel_id = request.channel_id if request.HasField('channel_id') else None
        return pb.ChannelId(channel_id=channels.create_channel(channel_id).id)

    @handle_errors
    async def Subscribe(self, request: pb.ChannelId, context):
        return pb.ListenerId(listener_id=channels.subscribe(request.channel_id))

    @handle_errors
    async def Broadcast(self, request: pb.BroadcastRequest, context):
        channels.get_channel(request.channel_id).broadcast(to_message(request.msg))
        return empty_pb2.Empty()

    @handle_errors
    async def Dispatch(self, request: pb.DispatchRequest, context):
        channels.get_channel(request.channel_id).dispatch(request.listener_id, to_message(request.msg))
        return empty_pb2.Empty()

    async def Stream(self, request: pb.ListenerRef, context):
        try:
            channels.get_connection(request.channel_id, request.listener_id)
            # message_stream starts the listener itself
            async for event in channels.get_channel(request.channel_id).message_stream(request.listener_id):
                yield to_event(event)
        except Exception as exc:
            await abort_on_error(context, 'Stream', exc)

    @handle_errors
    async def DeleteListener(self, request: pb.ListenerRef, context):
        channels.remove_listener(request.channel_id, request.listener_id)
        return empty_pb2.Empty()

    @handle_errors
    async def DeleteChannel(self, request: pb.ChannelId, context):
        channels.delete_channel(request.channel_id)
        return empty_pb2.Empty()

    @handle_errors
    async def GetState(self, request, context):
        state = pb.State()
        for channel_id, listener_ids in channels.get_state().items():
            state.channels[channel_id].listener_ids.extend(listener_ids)
        return state


async def serve():
    bootstrap()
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
