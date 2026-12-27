"""
Operations of both servers on channels and listeners.

With Redis, most of the work blocks until it answers, so coroutines run it in threads. In memory there is nothing to wait
for, so they run it at once. Functions starting with an underscore do the work, and block: don't call them from coroutines.
"""
import asyncio
import functools
from concurrent.futures import ThreadPoolExecutor
from os import getenv
from typing import AsyncIterable, Callable, Iterable

from eric_sse.exception import InvalidChannelException, InvalidConnectionException, ItemNotFound
from eric_sse.interfaces import ChannelRepositoryInterface
from eric_sse.message import MessageContract
from eric_sse.prefabs import SSEChannel
from eric_sse.servers import ChannelContainer

from eric_redis_queues import RedisConnection
from eric_redis_queues.repository import redis_channel_repository_builder

from eric_api_core.logging import logger

channel_container = ChannelContainer()

# A single thread for everything that changes which channels and listeners the server knows, and for broadcasts. One thing
# at a time, so it needs no locks, and broadcasts keep their order
channels_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix='channels')

# Set by activate_redis(): read it through the module, not with `from eric_api_core.channels import channel_repository`
channel_repository: ChannelRepositoryInterface[SSEChannel] | None = None


def activate_redis():
    logger.info('Setting up redis queues')
    global channel_repository

    redis_connection = RedisConnection(
        host=getenv("REDIS_HOST", "127.0.0.1"),
        port=int(getenv("REDIS_PORT", "6379")),
        db=int(getenv("REDIS_DB", "0"))
    )

    channel_repository = redis_channel_repository_builder(SSEChannel, redis_connection).build()

    for channel in channel_repository.load_all():
        channel_container.register(channel)


def _in_channels_worker(function: Callable):
    """Makes a coroutine of **function**, that doesn't block the event loop"""
    @functools.wraps(function)
    async def wrapper(*args):
        if channel_repository is None:
            return function(*args)
        return await asyncio.get_running_loop().run_in_executor(channels_worker, function, *args)
    return wrapper


def _new_channel(channel_id: str | None = None) -> SSEChannel:
    """Channels created through the repository get Redis backed connections, in memory ones otherwise"""
    if channel_repository is not None:
        return channel_repository.create({'channel_id': channel_id})
    return SSEChannel(channel_id=channel_id)


def _get_channel(channel_id: str, load_new_listeners: bool = True) -> SSEChannel:
    """
    The channel as it is stored, whatever other servers have done with it. Every operation has to start here, so that its
    answer doesn't depend on the server that gets the request. Only messages to a known listener don't, to be faster.

    Raises an ItemNotFound with Redis, or an InvalidChannelException in memory, if it doesn't exist.

    :param load_new_listeners: False if the operation doesn't need the listeners added by other servers.
    """
    if channel_repository is None:
        return channel_container.get(channel_id)
    try:
        channel = channel_container.get(channel_id)
    except InvalidChannelException:
        channel = channel_repository.load_one(channel_id)
        channel_container.register(channel)
        return channel

    # The same object is updated: open streams use it, and replacing it would leave them out of deletions
    stored_ids = set(channel_repository.connections_repository.load_ids(channel_id))
    if not stored_ids:  # Loading the channel tells if it exists, and without listeners it is cheap
        try:
            channel_repository.load_one(channel_id)
        except ItemNotFound:
            _forget_channel(channel)
            raise
    known_ids = {connection.id for connection in channel.get_connections()}
    for connection_id in known_ids - stored_ids:
        channel.remove_connection(connection_id)
    if load_new_listeners:
        _load_connections(channel, stored_ids - known_ids)
    return channel


def _load_connections(channel: SSEChannel, connection_ids: set[str]):
    connections_repository = channel_repository.connections_repository
    if len(connection_ids) == 1:
        try:
            channel.register_connection(connections_repository.load_one(channel.id, *connection_ids))
        except ItemNotFound:
            pass  # Deleted meanwhile
    elif connection_ids:  # Loading all of them makes fewer calls than loading some one by one
        for connection in connections_repository.load_all(channel.id):
            if connection.id in connection_ids:
                channel.register_connection(connection)


def _forget_channel(channel: SSEChannel):
    for connection in channel.get_connections():
        channel.remove_connection(connection.id)  # Ends its stream
    channel_container.rm(channel.id)


def _channel_exists(channel_id: str) -> bool:
    try:
        _get_channel(channel_id)
    except (InvalidChannelException, ItemNotFound):
        return False
    return True


def _create_channel(channel_id: str | None = None) -> SSEChannel:
    # Looks in Redis too: persisting a channel created by another server would delete its listeners
    if channel_id is not None and _channel_exists(channel_id):
        raise InvalidChannelException(f'Channel with id {channel_id} already exists')
    created_channel = _new_channel(channel_id)
    channel_container.register(created_channel)
    if channel_repository is not None:
        channel_repository.persist(created_channel)
    return created_channel


def open_channel(channel_id: str):
    """Creates a channel if it doesn't exist. It blocks: use it only before the server starts"""
    if not _channel_exists(channel_id):
        _create_channel(channel_id)


def _in_known_order(stored_ids: Iterable[str], known_ids: Iterable[str]) -> list[str]:
    """Redis doesn't keep the order of creation: this server knows it for what was created through it. The others go last"""
    stored_ids = dict.fromkeys(stored_ids)
    known_ids = [known_id for known_id in known_ids if known_id in stored_ids]
    return list(dict.fromkeys([*known_ids, *stored_ids]))


def _stored_channel_ids() -> list[str]:
    return _in_known_order(channel_repository.load_ids(), list(channel_container.get_all_ids()))


def _stored_state() -> dict[str, list[str]]:
    state = {}
    for channel_id in _stored_channel_ids():
        try:
            known_ids = [connection.id for connection in channel_container.get(channel_id).get_connections()]
        except InvalidChannelException:
            known_ids = []
        state[channel_id] = _in_known_order(channel_repository.connections_repository.load_ids(channel_id), known_ids)
    return state


# With Redis, the following ones return what is stored, as other servers add and delete channels and listeners too. They
# change nothing, so they don't need the channels worker, and broadcasts don't wait for them

async def get_channel_ids() -> list[str]:
    if channel_repository is None:
        return list(channel_container.get_all_ids())
    return await asyncio.to_thread(_stored_channel_ids)


async def get_state() -> dict[str, list[str]]:
    """Channels ids with their listeners ids"""
    if channel_repository is None:
        return {
            channel_id: [c.id for c in channel_container.get(channel_id).get_connections()]
            for channel_id in channel_container.get_all_ids()
        }
    return await asyncio.to_thread(_stored_state)


@_in_channels_worker
def create_channel(channel_id: str | None = None) -> str:
    """Returns the id of the created channel"""
    return _create_channel(channel_id).id


@_in_channels_worker
def subscribe(channel_id: str) -> str:
    """Returns the id of the created listener"""
    connection = _get_channel(channel_id, load_new_listeners=False).add_connection()
    if channel_repository is not None:
        # Not the whole channel: that would delete the listeners added by other servers, unknown to this one
        channel_repository.connections_repository.persist(channel_id, connection)
    # In eric-sse 3 connections are what channels address: their id is exposed as listener id for compatibility
    return connection.id


@_in_channels_worker
def remove_listener(channel_id: str, listener_id: str):
    _get_channel(channel_id).remove_connection(listener_id)
    if channel_repository is not None:
        channel_repository.connections_repository.delete(channel_id, listener_id)


@_in_channels_worker
def delete_channel(channel_id: str):
    channel = _get_channel(channel_id, load_new_listeners=False)
    if channel_repository is not None:
        channel_repository.delete(channel_id)
    _forget_channel(channel)


@_in_channels_worker
def broadcast(channel_id: str, msg: MessageContract):
    _get_channel(channel_id).broadcast(msg)


@_in_channels_worker
def _check_listener(channel_id: str, listener_id: str):
    """Loads it if it is new. Raises an InvalidConnectionException if it doesn't exist"""
    _get_channel(channel_id).get_connection(listener_id)


async def dispatch(channel_id: str, listener_id: str, msg: MessageContract):
    """
    Known listeners are not looked up in Redis, that would take 3 round trips instead of 1. So, if another server has
    deleted one of them, its messages are lost without an error until this server uses the channel for anything else.
    """
    try:
        channel = channel_container.get(channel_id)
        channel.get_connection(listener_id)
    except (InvalidChannelException, InvalidConnectionException):
        await _check_listener(channel_id, listener_id)
        channel = channel_container.get(channel_id)
    await channel.dispatch_async(listener_id, msg)


async def open_stream(channel_id: str, listener_id: str) -> AsyncIterable[dict]:
    """Events of a listener. Raises the errors of unknown channels and listeners at once, not when it is iterated"""
    await _check_listener(channel_id, listener_id)
    return channel_container.get(channel_id).message_stream(listener_id)


def broadcast_log(channel_id: str, msg: MessageContract):
    """
    Broadcasts a log record, from any thread and without waiting. It is dropped if the channel has been deleted, or if it fails.

    It must not log anything: that would broadcast another record, and so on.
    """
    def broadcast_if_exists():
        try:
            _get_channel(channel_id).broadcast(msg)
        except (InvalidChannelException, ItemNotFound):
            pass

    if channel_repository is None:
        broadcast_if_exists()
    else:
        channels_worker.submit(broadcast_if_exists)
