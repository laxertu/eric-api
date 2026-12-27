from os import getenv

from eric_sse.exception import InvalidChannelException, InvalidConnectionException, ItemNotFound
from eric_sse.interfaces import ChannelRepositoryInterface
from eric_sse.message import MessageContract
from eric_sse.prefabs import SSEChannel
from eric_sse.servers import ChannelContainer

from eric_redis_queues import RedisConnection
from eric_redis_queues.repository import redis_channel_repository_builder

from eric_api_core.logging import logger

channel_container = ChannelContainer()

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


def new_channel(channel_id: str | None = None) -> SSEChannel:
    """Channels created through the repository get Redis backed connections, in memory ones otherwise"""
    if channel_repository is not None:
        return channel_repository.create({'channel_id': channel_id})
    return SSEChannel(channel_id=channel_id)


# Below functions are to allow external updates to Redis db (other clients) are detected y handled
def refresh_channels():
    if channel_repository is not None:
        registered_ids = set(channel_container.get_all_ids())
        for persisted_channel in channel_repository.load_all():
            if persisted_channel.id not in registered_ids:
                channel_container.register(persisted_channel)


def get_channel(channel_id: str) -> SSEChannel:
    try:
        return channel_container.get(channel_id)
    except InvalidChannelException:
        if channel_repository is not None:
            logger.debug(f'No channel found with id {channel_id}. Reading from persistence layer')
            fetched_channel = channel_repository.load_one(channel_id)
            channel_container.register(fetched_channel)
            return channel_container.get(channel_id)
        raise


def get_connection(channel_id: str, connection_id: str):
    try:
        selected_channel = get_channel(channel_id)
        return selected_channel.get_connection(connection_id)
    except (InvalidChannelException, InvalidConnectionException):
        if channel_repository is not None:
            # refresh channel and retry
            logger.debug(f'No connection with id {connection_id}. Reading from persistence layer')
            if channel_id in channel_container.get_all_ids():
                channel_container.rm(channel_id)
            channel_container.register(channel_repository.load_one(channel_id))
            selected_channel = get_channel(channel_id)
            return selected_channel.get_connection(connection_id)
        raise


def get_channel_ids() -> list[str]:
    refresh_channels()
    return list(channel_container.get_all_ids())


def get_state() -> dict[str, list[str]]:
    """Channels ids with their listeners ids"""
    refresh_channels()
    return {
        channel_id: [c.id for c in channel_container.get(channel_id).get_connections()]
        for channel_id in channel_container.get_all_ids()
    }


def _channel_exists(channel_id: str) -> bool:
    try:
        get_channel(channel_id)
    except (InvalidChannelException, ItemNotFound):
        return False
    return True


def create_channel(channel_id: str | None = None) -> SSEChannel:
    # Looks in Redis too: persisting a channel created by another server would delete its listeners
    if channel_id is not None and _channel_exists(channel_id):
        raise InvalidChannelException(f'Channel with id {channel_id} already exists')
    created_channel = new_channel(channel_id)
    channel_container.register(created_channel)
    if channel_repository is not None:
        channel_repository.persist(created_channel)
    return created_channel


def subscribe(channel_id: str) -> str:
    """Returns the id of the created listener"""
    my_channel = get_channel(channel_id)
    if channel_repository is not None:
        channel_repository.load_one(channel_id)  # Raises an ItemNotFound if another server deleted it
    connection = my_channel.add_connection()
    if channel_repository is not None:
        # Not the whole channel: that would delete the listeners added by other servers, unknown to this one
        channel_repository.connections_repository.persist(channel_id, connection)
    # In eric-sse 3 connections are what channels address: their id is exposed as listener id for compatibility
    return connection.id


def remove_listener(channel_id: str, listener_id: str):
    channel_object = get_channel(channel_id)
    channel_object.remove_connection(listener_id)
    if channel_repository is not None:
        channel_repository.connections_repository.delete(channel_id, listener_id)


def broadcast(channel_id: str, msg: MessageContract):
    if channel_repository is not None:
        # Not the channel in memory, that doesn't know the listeners added by other servers
        channel = channel_repository.load_one(channel_id)
    else:
        channel = get_channel(channel_id)
    channel.broadcast(msg)


def dispatch(channel_id: str, listener_id: str, msg: MessageContract):
    get_connection(channel_id, listener_id)  # Loads it if it was added by another server
    get_channel(channel_id).dispatch(listener_id, msg)


def delete_channel(channel_id: str):
    if channel_repository is not None:
        channel_repository.delete(channel_id)
    channel_container.rm(channel_id)
