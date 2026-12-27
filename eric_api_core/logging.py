from logging import Handler, getLogger
from typing import Callable

from eric_sse.message import Message

# Logger of both servers: the logging channel, when active, receives its records
logger = getLogger('eric_api')


class EricHandler(Handler):
    """Sends log records as messages"""

    def __init__(self, send: Callable[[Message], None], level=0):
        super().__init__(level)
        self.__send = send

    def emit(self, record):
        try:
            self.__send(Message(msg_type=record.levelname, msg_payload=self.format(record)))
        except Exception:
            self.handleError(record)
