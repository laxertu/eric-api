"""
End to end tests for servers sharing the same Redis database, e.g. REST and gRPC ones, or several REST ones.

Run against two running REST servers:

    python -m e2e_tests.run_shared_storage http://127.0.0.1:8000 http://127.0.0.1:8001

Redis is the one of REDIS_HOST and REDIS_PORT. WARNING: it is paused for a second, for all its clients.
"""
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from os import getenv
from uuid import uuid4

from redis import Redis
from requests import delete, get, post
from sseclient import SSEClient

FIRST_HOST, SECOND_HOST = sys.argv[1:3]
CHANNEL_ID = f'shared/{uuid4()}'  # New each time: servers keep in memory the channels of previous runs


def create_channel(host: str, channel_id: str = CHANNEL_ID):
    return post(f'{host}/channel/create', params={'channel_id': channel_id})


def subscribe(host: str, channel_id: str) -> str:
    response = post(f'{host}/subscribe', params={'channel_id': channel_id})
    assert response.status_code == 200, response.text
    return response.json()['listener_id']


def send_stop(host: str, channel_id: str, listener_id: str):
    response = post(
        f'{host}/dispatch',
        params={'channel_id': channel_id, 'listener_id': listener_id},
        json={'type': 'stop', 'payload': listener_id}
    )
    assert response.status_code == 200, response.text


def receive(host: str, channel_id: str, listener_id: str) -> str:
    """Payload of the first message of the stream. Raises an HTTPError if the listener doesn't exist"""
    return next(iter(SSEClient(f'{host}/stream/{channel_id}/{listener_id}'))).data


# A channel created by a server can't be created again by another one: it would lose its listeners
assert create_channel(FIRST_HOST).status_code == 200
listener_id = subscribe(FIRST_HOST, CHANNEL_ID)

response = create_channel(SECOND_HOST)
assert response.status_code == 400, f'Existing channel created again: {response.status_code} {response.text}'
assert 'already exists' in response.json()['message']
assert get(f'{SECOND_HOST}/').json()[CHANNEL_ID] == [listener_id]

# And its listeners still get their messages
sent = post(
    f'{SECOND_HOST}/dispatch',
    params={'channel_id': CHANNEL_ID, 'listener_id': listener_id},
    json={'type': 'test', 'payload': 'hello'}
)
assert sent.status_code == 200, sent.text

assert delete(f'{FIRST_HOST}/channel/{CHANNEL_ID}').status_code == 200

# Both servers know a channel: listeners added or removed through one of them don't affect those of the other
channel_id = f'shared/{uuid4()}'
assert create_channel(FIRST_HOST, channel_id).status_code == 200
assert channel_id in get(f'{SECOND_HOST}/').json()

first_listener = subscribe(FIRST_HOST, channel_id)
send_stop(FIRST_HOST, channel_id, first_listener)
second_listener = subscribe(SECOND_HOST, channel_id)
send_stop(SECOND_HOST, channel_id, second_listener)
removed_listener = subscribe(SECOND_HOST, channel_id)
assert delete(f'{SECOND_HOST}/listener/{channel_id}/{removed_listener}').status_code == 200

# Each one is streamed by the other server, that finds it in Redis with its message
assert receive(SECOND_HOST, channel_id, first_listener) == first_listener
assert receive(FIRST_HOST, channel_id, second_listener) == second_listener

# Messages sent through a server reach the listeners added through the other one
broadcast_listener = subscribe(FIRST_HOST, channel_id)
response = post(f'{SECOND_HOST}/broadcast', params={'channel_id': channel_id}, json={'type': 'stop', 'payload': 'to all'})
assert response.status_code == 200, response.text
send_stop(FIRST_HOST, channel_id, broadcast_listener)  # Sent later: received first only if the broadcast is lost
assert receive(FIRST_HOST, channel_id, broadcast_listener) == 'to all'

dispatch_listener = subscribe(FIRST_HOST, channel_id)
send_stop(SECOND_HOST, channel_id, dispatch_listener)
assert receive(FIRST_HOST, channel_id, dispatch_listener) == dispatch_listener

# Servers list what is stored, not only what they know: channels and listeners that the other one adds and deletes
state = get(f'{SECOND_HOST}/').json()[channel_id]
new_listener, other_channel = subscribe(FIRST_HOST, channel_id), f'shared/{uuid4()}'
assert create_channel(FIRST_HOST, other_channel).status_code == 200
assert sorted(get(f'{SECOND_HOST}/').json()[channel_id]) == sorted([*state, new_listener])
assert other_channel in get(f'{SECOND_HOST}/channels').json()
assert delete(f'{FIRST_HOST}/listener/{channel_id}/{new_listener}').status_code == 200
assert delete(f'{FIRST_HOST}/channel/{other_channel}').status_code == 200
assert sorted(get(f'{SECOND_HOST}/').json()[channel_id]) == sorted(state)
assert other_channel not in get(f'{SECOND_HOST}/').json()
assert other_channel not in get(f'{SECOND_HOST}/channels').json()

# A broadcast finds many listeners that the server doesn't know yet
new_listeners = [subscribe(FIRST_HOST, channel_id) for _ in range(5)]
response = post(f'{SECOND_HOST}/broadcast', params={'channel_id': channel_id}, json={'type': 'stop', 'payload': 'to many'})
assert response.status_code == 200, response.text
for new_listener in new_listeners:
    send_stop(FIRST_HOST, channel_id, new_listener)  # Received first only if the broadcast is lost
    assert receive(FIRST_HOST, channel_id, new_listener) == 'to many'

# Many first messages at once, to listeners that the server doesn't know yet
new_listeners = [subscribe(FIRST_HOST, channel_id) for _ in range(20)]
with ThreadPoolExecutor(len(new_listeners)) as clients:
    list(clients.map(lambda listener: send_stop(SECOND_HOST, channel_id, listener), new_listeners))
for new_listener in new_listeners:
    assert receive(FIRST_HOST, channel_id, new_listener) == new_listener

# Deleting a listener ends its stream, also if the server has met listeners of the other one meanwhile
streamed_listener = subscribe(SECOND_HOST, channel_id)
with get(f'{SECOND_HOST}/stream/{channel_id}/{streamed_listener}', stream=True, timeout=5) as stream:
    send_stop(SECOND_HOST, channel_id, subscribe(FIRST_HOST, channel_id))
    assert delete(f'{SECOND_HOST}/listener/{channel_id}/{streamed_listener}').status_code == 200
    assert 'InvalidConnectionException' in stream.text  # Raises a timeout if the stream doesn't end

# Answers don't depend on the server that gets the request, whatever the other one has done
other_channel = f'shared/{uuid4()}'
assert create_channel(FIRST_HOST, other_channel).status_code == 200
kept_listener = subscribe(SECOND_HOST, other_channel)  # From now on, both servers know the channel
other_listener = subscribe(FIRST_HOST, other_channel)

response = delete(f'{SECOND_HOST}/listener/{other_channel}/{other_listener}')
assert response.status_code == 200, f'Listener of the other server not deleted: {response.status_code} {response.text}'
assert get(f'{FIRST_HOST}/').json()[other_channel] == [kept_listener]
for host in (FIRST_HOST, SECOND_HOST):
    assert delete(f'{host}/listener/{other_channel}/{other_listener}').status_code == 400
    assert get(f'{host}/stream/{other_channel}/{other_listener}', timeout=5).status_code == 400

assert delete(f'{FIRST_HOST}/channel/{other_channel}').status_code == 200
for host in (FIRST_HOST, SECOND_HOST):
    assert delete(f'{host}/channel/{other_channel}').status_code == 404
    assert get(f'{host}/stream/{other_channel}/{kept_listener}', timeout=5).status_code == 404

assert create_channel(FIRST_HOST, other_channel).status_code == 200
response = delete(f'{SECOND_HOST}/channel/{other_channel}')
assert response.status_code == 200, f'Channel of the other server not deleted: {response.status_code} {response.text}'
assert create_channel(FIRST_HOST, other_channel).status_code == 200, 'A deleted channel can be created again'
assert get(f'{FIRST_HOST}/').json()[other_channel] == []
assert delete(f'{SECOND_HOST}/channel/{other_channel}').status_code == 200

# While Redis doesn't answer, a server still attends requests that don't need it
with ThreadPoolExecutor(3) as clients:
    Redis(host=getenv('REDIS_HOST', '127.0.0.1'), port=int(getenv('REDIS_PORT', '6379'))).client_pause(1000)
    waiting = [
        clients.submit(send_stop, FIRST_HOST, channel_id, first_listener),
        clients.submit(post, f'{FIRST_HOST}/broadcast', params={'channel_id': channel_id}, json={'type': 'a', 'payload': 1}),
        clients.submit(subscribe, FIRST_HOST, channel_id),
    ]
    time.sleep(0.2)
    start = time.monotonic()
    assert get(f'{FIRST_HOST}/openapi.json').status_code == 200
    elapsed = time.monotonic() - start
    assert elapsed < 0.4, f'Blocked by Redis for {elapsed:.2f} s'
    assert not any(request.done() for request in waiting), 'Redis was not paused'
    for request in waiting:
        request.result()  # Attended when Redis is back

# A channel deleted by a server has no new listeners in the other one
assert delete(f'{FIRST_HOST}/channel/{channel_id}').status_code == 200
response = post(f'{SECOND_HOST}/subscribe', params={'channel_id': channel_id})
assert response.status_code == 404, f'Subscribed to a deleted channel: {response.status_code} {response.text}'
response = post(f'{SECOND_HOST}/broadcast', params={'channel_id': channel_id}, json={'type': 'test', 'payload': None})
assert response.status_code == 404, f'Broadcast to a deleted channel: {response.status_code} {response.text}'

print("OK")
