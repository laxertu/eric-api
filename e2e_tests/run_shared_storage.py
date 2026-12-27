"""
End to end tests for servers sharing the same Redis database, e.g. REST and gRPC ones, or several REST ones.

Run against two running REST servers:

    python -m e2e_tests.run_shared_storage http://127.0.0.1:8000 http://127.0.0.1:8001
"""
import sys
from uuid import uuid4

from requests import delete, get, post

FIRST_HOST, SECOND_HOST = sys.argv[1:3]
CHANNEL_ID = f'shared/{uuid4()}'  # New each time: servers keep in memory the channels of previous runs


def create_channel(host: str):
    return post(f'{host}/channel/create', params={'channel_id': CHANNEL_ID})


# A channel created by a server can't be created again by another one: it would lose its listeners
assert create_channel(FIRST_HOST).status_code == 200
listener_id = post(f'{FIRST_HOST}/subscribe', params={'channel_id': CHANNEL_ID}).json()['listener_id']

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
print("OK")
