import functools
import logging
from os import getenv

from dotenv import load_dotenv

from eric_api_core import channels
from eric_api_core.logging import EricHandler, logger

_bootstrapped = False


def activate_logging_channel(channel_id: str):
    channels.open_channel(channel_id)
    logger.addHandler(EricHandler(functools.partial(channels.broadcast_log, channel_id)))
    logger.debug('logging channel activated')


def bootstrap():
    """Applies .eric-api.env configuration. Runs once: later calls do nothing"""
    global _bootstrapped
    if _bootstrapped:
        return
    _bootstrapped = True

    load_dotenv('.eric-api.env')
    logging.basicConfig(level=logging.getLevelName(getenv('LOGLEVEL', 'INFO')))

    if getenv("QUEUES_FACTORY") == "redis":
        channels.activate_redis()

    if getenv("LOGGING_CHANNEL") is not None:
        logger.info("Setting up logging channel")
        activate_logging_channel(getenv("LOGGING_CHANNEL"))
