"""
End to end tests for servers sharing the same Redis database, e.g. REST and gRPC ones, or several REST ones.

Run against two running REST servers:

    python -m e2e_tests.run_shared_storage http://127.0.0.1:8000 http://127.0.0.1:8001
"""
import sys
from uuid import uuid4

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

# A channel deleted by a server has no new listeners in the other one
assert delete(f'{FIRST_HOST}/channel/{channel_id}').status_code == 200
response = post(f'{SECOND_HOST}/subscribe', params={'channel_id': channel_id})
assert response.status_code == 404, f'Subscribed to a deleted channel: {response.status_code} {response.text}'
response = post(f'{SECOND_HOST}/broadcast', params={'channel_id': channel_id}, json={'type': 'test', 'payload': None})
assert response.status_code == 404, f'Broadcast to a deleted channel: {response.status_code} {response.text}'

print("OK")
