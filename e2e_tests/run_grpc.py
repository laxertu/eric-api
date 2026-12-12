"""
End to end tests for the gRPC server (eric_grpc_server.py), the counterpart of run.py.

Run against a running server (WARNING: deletes all its channels):

    python -m e2e_tests.run_grpc [host:port]
"""
import sys

import grpc
from google.protobuf import empty_pb2, json_format, struct_pb2

from eric_grpc import eric_api_pb2 as pb
from eric_grpc import eric_api_pb2_grpc as pb_grpc

try:
    API_HOST = sys.argv[1]
except IndexError:
    API_HOST = '127.0.0.1:50051'

STREAM_TIMEOUT_SECONDS = 10

# Unknown channels are INVALID_ARGUMENT in memory, NOT_FOUND when they are looked up in Redis (as REST 400 / 404)
NOT_FOUND_CODES = (grpc.StatusCode.INVALID_ARGUMENT, grpc.StatusCode.NOT_FOUND)

stub = pb_grpc.EricApiStub(grpc.insecure_channel(API_HOST))
EMPTY = empty_pb2.Empty()


def message(t: str, pl) -> pb.Message:
    return pb.Message(type=t, payload=json_format.ParseDict(pl, struct_pb2.Value()))


def create_channel(channel_id: str | None = None) -> str:
    request = pb.CreateChannelRequest() if channel_id is None else pb.CreateChannelRequest(channel_id=channel_id)
    created_id = stub.CreateChannel(request).channel_id
    assert created_id
    if channel_id is not None:
        assert created_id == channel_id
    return created_id


def subscribe(channel_id: str) -> str:
    listener_id = stub.Subscribe(pb.ChannelId(channel_id=channel_id)).listener_id
    assert listener_id
    return listener_id


def delete_channel(channel_id: str):
    print('deleting', channel_id)
    stub.DeleteChannel(pb.ChannelId(channel_id=channel_id))


def delete_listener(channel_id: str, listener_id: str):
    stub.DeleteListener(pb.ListenerRef(channel_id=channel_id, listener_id=listener_id))


def dispatch(channel_id: str, listener_id: str, t: str, pl):
    stub.Dispatch(pb.DispatchRequest(channel_id=channel_id, listener_id=listener_id, msg=message(t, pl)))


def broadcast(channel_id: str, t: str, pl):
    stub.Broadcast(pb.BroadcastRequest(channel_id=channel_id, msg=message(t, pl)))


def do_stream(channel_id: str, listener_id: str) -> list[tuple[str, object]]:
    """Returns (event, data) pairs received until a 'stop' event"""
    received = []
    stream = stub.Stream(pb.ListenerRef(channel_id=channel_id, listener_id=listener_id), timeout=STREAM_TIMEOUT_SECONDS)
    for event in stream:
        data = json_format.MessageToDict(event.data)
        print(event.event, data)
        received.append((event.event, data))
        if event.event == 'stop':
            stream.cancel()
            break
    print("done")
    return received


def get_state() -> dict[str, list[str]]:
    return {k: list(v.listener_ids) for k, v in stub.GetState(EMPTY).channels.items()}


def assert_rpc_error(call, codes=NOT_FOUND_CODES):
    try:
        call()
    except grpc.RpcError as e:
        assert e.code() in codes, f'unexpected {e.code()}: {e.details()}'
    else:
        raise AssertionError('RpcError expected')


def clean():
    channels = list(stub.GetChannels(EMPTY).channel_ids)
    if len(channels) == 0:
        print("No channels found")
    else:
        print("Found {} channels".format(len(channels)))
        for c in channels:
            print(c)
            stub.DeleteChannel(pb.ChannelId(channel_id=c))


clean()

print("create channel")

ch_id_1 = create_channel()
listener_id_1 = subscribe(ch_id_1)
listener_id_2 = subscribe(ch_id_1)
dispatch(channel_id=ch_id_1, listener_id=listener_id_1, t='test', pl={'a': 1})

# Add a channel
ch_id_2 = create_channel()
listener_id_3 = subscribe(ch_id_2)

assert set(stub.GetChannels(EMPTY).channel_ids) == {ch_id_1, ch_id_2}

broadcast(ch_id_1, 'stop', 'stop')
broadcast(ch_id_2, 'stop', 'stop')

# Dispatched message reaches its listener only, broadcast reaches everyone
assert do_stream(ch_id_1, listener_id_1) == [('test', {'a': 1}), ('stop', 'stop')]
assert do_stream(ch_id_1, listener_id_2) == [('stop', 'stop')]
assert do_stream(ch_id_2, listener_id_3) == [('stop', 'stop')]

assert_rpc_error(lambda: do_stream('fake_channel', 'fake_listener'))
assert_rpc_error(lambda: dispatch(channel_id='fake_channel', listener_id='fake_listener', t='test', pl={'a': 1}))
assert_rpc_error(lambda: broadcast(channel_id='fake_channel', t='test', pl={'a': 1}))
assert_rpc_error(lambda: subscribe('fake_channel'))

assert get_state() == {
    ch_id_1: [listener_id_1, listener_id_2],
    ch_id_2: [listener_id_3]
}

clean()

# Channel id given by client, and JSON payloads of every kind
ch_id_3 = create_channel('grpc_e2e_channel')
listener_id_5 = subscribe(ch_id_3)
payloads = [{'nested': {'list': [1, 'two', None]}}, [1, 2], 'text', 1.5, True, None]
for payload in payloads:
    broadcast(ch_id_3, 'payload', payload)
broadcast(ch_id_3, 'stop', 'stop')
assert do_stream(ch_id_3, listener_id_5) == [('payload', p) for p in payloads] + [('stop', 'stop')]
delete_channel(ch_id_3)

ch_id_4 = create_channel()
listener_id_4 = subscribe(ch_id_4)
delete_listener(ch_id_4, listener_id_4)
assert get_state() == {
    ch_id_4: []
}
assert_rpc_error(lambda: do_stream(ch_id_4, listener_id_4))

delete_channel(ch_id_4)

assert get_state() == {}
assert list(stub.GetChannels(EMPTY).channel_ids) == []

print("OK")
