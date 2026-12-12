import logging
from os import getenv

from dotenv import load_dotenv

from eric_api_core import channels
from eric_api_core.logging import EricHandler, logger

_bootstrapped = False


def activate_logging_channel(channel_id: str):
    if channel_id not in channels.channel_container.get_all_ids():
        logging_channel = channels.new_channel(channel_id)
        channels.channel_container.register(logging_channel)
    else:
        logging_channel = channels.channel_container.get(channel_id)

    logger.addHandler(EricHandler(logging_channel))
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
