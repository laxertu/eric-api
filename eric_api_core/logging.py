from logging import Handler, getLogger

from eric_sse.entities import AbstractChannel
from eric_sse.message import Message

# Logger of both servers: the logging channel, when active, receives its records
logger = getLogger('eric_api')


class EricHandler(Handler):
    """Broadcasts log records to a channel"""

    def __init__(self, error_dispatching_channel: AbstractChannel, level=0):
        super().__init__(level)
        self.__channel = error_dispatching_channel

    def emit(self, record):
        self.__channel.broadcast(Message(msg_type=record.levelname, msg_payload=self.format(record)))
