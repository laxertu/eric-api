import json
import sys
from urllib.parse import quote

from requests import get, post, put, delete, HTTPError

from sseclient import SSEClient

try:
    API_HOST = sys.argv[1]
except IndexError:
    API_HOST = 'http://127.0.0.1:8000'

# Unknown channels are 400 in memory, 404 when they are looked up in Redis
NOT_FOUND_CODES = (400, 404)

def create_channel(channel_id: str | None = None) -> str:
    create_response = post(f'{API_HOST}/channel/create', {"channel_id": channel_id}).json()
    assert 'channel_id' in create_response
    return create_response['channel_id']

def subscribe(channel_id: str):
    subscribe_response = post(f'{API_HOST}/subscribe?channel_id={channel_id}').json()
    assert 'listener_id' in subscribe_response

    return subscribe_response['listener_id']

def delete_channel(channel_id: str):
    print('deleting', channel_id)
    deletion_response = delete(f'{API_HOST}/channel/{channel_id}')
    assert deletion_response.status_code == 200

def delete_listener(channel_id, listener_id):
    response = delete(f"{API_HOST}/listener/{channel_id}/{listener_id}")
    assert response.status_code == 200

def dispatch(channel_id:str, listener_id:str, t: str, pl):
    return post(
        f'{API_HOST}/dispatch?channel_id={channel_id}&listener_id={listener_id}',
        json={'type': t, 'payload': pl}
    )


def broadcast(channel_id: str, t: str, pl):
    return post(
        f'{API_HOST}/broadcast?channel_id={channel_id}',
        json={'type': t, 'payload': pl}
    )

def do_stream(channel_id, listener_id):
    """Returns the data of the events received before 'stop'"""
    client = SSEClient(f'{API_HOST}/stream/{channel_id}/{listener_id}')
    received = []

    for m in client:
        print(m.data)
        if m.event == 'stop':
            break
        received.append(m.data)
    print("done")
    return received

def clean():
    channels = get(f'{API_HOST}/channels').json()
    if len(channels) == 0:
        print("No channels found")
    else:
        print("Found {} channels".format(len(channels)))
        for c in channels:
            print(c)
            deletion_response = delete(f'{API_HOST}/channel/{c}')
            assert deletion_response.status_code == 200


clean()

print("create channel")

ch_id_1 = create_channel()
listener_id_1 = subscribe(ch_id_1)
listener_id_2 = subscribe(ch_id_1)
# Text is streamed as it is, any other payload as JSON
json_payloads = [{'a': 1, 'b': [None, "it's", 'è']}, [1, 'two'], 3, 1.5, None]
for payload in ['plain text', *json_payloads]:
    dispatch_response = dispatch(channel_id=ch_id_1, listener_id=listener_id_1, t='test', pl=payload)
    assert dispatch_response.status_code == 200

# Add a channel
ch_id_2 = create_channel()
listener_id_3 = subscribe(ch_id_2)

broadcast_response = broadcast(ch_id_1,'stop', 'stop')
assert broadcast_response.status_code == 200

broadcast_response = broadcast(ch_id_2,'stop', 'stop')
assert broadcast_response.status_code == 200

text, *encoded = do_stream(ch_id_1, listener_id_1)
assert text == 'plain text'
assert [json.loads(data) for data in encoded] == json_payloads
try:
    do_stream('fake_channel', 'fake_listener')
except HTTPError as e:
    assert e.response.status_code in NOT_FOUND_CODES
else:
    raise AssertionError('HTTPError expected')

dispatch_response = dispatch(channel_id='fake_channel', listener_id='fake_listener', t='test', pl={'a': 1})
assert dispatch_response.status_code in NOT_FOUND_CODES

broadcast_response = broadcast(channel_id='fake_channel', t='test', pl={'a': 1})
assert broadcast_response.status_code in NOT_FOUND_CODES


channels_and_listeners = get(f'{API_HOST}/').json()

assert channels_and_listeners == {
    ch_id_1: [listener_id_1, listener_id_2],
    ch_id_2: [listener_id_3]
}

clean()

ch_id_4 = create_channel()
listener_id_4 = subscribe(ch_id_4)
delete_listener(ch_id_4, listener_id_4)
channels_and_listeners = get(f'{API_HOST}/').json()

assert channels_and_listeners == {
    ch_id_4: []
}

delete_channel(ch_id_4)

channels_and_listeners = get(f'{API_HOST}/').json()
assert channels_and_listeners == {}

# Channel ids can contain slashes, encoded or not in the path
ch_id_5 = 'a/b c'
assert post(f'{API_HOST}/channel/create', params={'channel_id': ch_id_5}).json() == {'channel_id': ch_id_5}
for path_id in [quote(ch_id_5, safe=''), ch_id_5]:
    listener_id_5 = subscribe(ch_id_5)
    assert broadcast(ch_id_5, 'test', 'slash').status_code == 200
    assert broadcast(ch_id_5, 'stop', 'stop').status_code == 200
    assert do_stream(path_id, listener_id_5) == ['slash']
    delete_listener(path_id, listener_id_5)
    assert get(f'{API_HOST}/').json() == {ch_id_5: []}

delete_channel(quote(ch_id_5, safe=''))
assert get(f'{API_HOST}/').json() == {}

# Deleting a channel ends its streams
ch_id_6 = create_channel()
with get(f'{API_HOST}/stream/{ch_id_6}/{subscribe(ch_id_6)}', stream=True, timeout=10) as stream:
    delete_channel(ch_id_6)
    assert 'InvalidConnectionException' in stream.text  # Raises a timeout if the stream doesn't end

print("OK")
