from google.protobuf import empty_pb2 as _empty_pb2
from google.protobuf import struct_pb2 as _struct_pb2
from google.protobuf.internal import containers as _containers
from google.protobuf import descriptor as _descriptor
from google.protobuf import message as _message
from typing import ClassVar as _ClassVar, Iterable as _Iterable, Mapping as _Mapping, Optional as _Optional, Union as _Union

DESCRIPTOR: _descriptor.FileDescriptor

class ChannelId(_message.Message):
    __slots__ = ("channel_id",)
    CHANNEL_ID_FIELD_NUMBER: _ClassVar[int]
    channel_id: str
    def __init__(self, channel_id: _Optional[str] = ...) -> None: ...

class ChannelIds(_message.Message):
    __slots__ = ("channel_ids",)
    CHANNEL_IDS_FIELD_NUMBER: _ClassVar[int]
    channel_ids: _containers.RepeatedScalarFieldContainer[str]
    def __init__(self, channel_ids: _Optional[_Iterable[str]] = ...) -> None: ...

class CreateChannelRequest(_message.Message):
    __slots__ = ("channel_id",)
    CHANNEL_ID_FIELD_NUMBER: _ClassVar[int]
    channel_id: str
    def __init__(self, channel_id: _Optional[str] = ...) -> None: ...

class ListenerId(_message.Message):
    __slots__ = ("listener_id",)
    LISTENER_ID_FIELD_NUMBER: _ClassVar[int]
    listener_id: str
    def __init__(self, listener_id: _Optional[str] = ...) -> None: ...

class ListenerRef(_message.Message):
    __slots__ = ("channel_id", "listener_id")
    CHANNEL_ID_FIELD_NUMBER: _ClassVar[int]
    LISTENER_ID_FIELD_NUMBER: _ClassVar[int]
    channel_id: str
    listener_id: str
    def __init__(self, channel_id: _Optional[str] = ..., listener_id: _Optional[str] = ...) -> None: ...

class Message(_message.Message):
    __slots__ = ("type", "payload")
    TYPE_FIELD_NUMBER: _ClassVar[int]
    PAYLOAD_FIELD_NUMBER: _ClassVar[int]
    type: str
    payload: _struct_pb2.Value
    def __init__(self, type: _Optional[str] = ..., payload: _Optional[_Union[_struct_pb2.Value, _Mapping]] = ...) -> None: ...

class BroadcastRequest(_message.Message):
    __slots__ = ("channel_id", "msg")
    CHANNEL_ID_FIELD_NUMBER: _ClassVar[int]
    MSG_FIELD_NUMBER: _ClassVar[int]
    channel_id: str
    msg: Message
    def __init__(self, channel_id: _Optional[str] = ..., msg: _Optional[_Union[Message, _Mapping]] = ...) -> None: ...

class DispatchRequest(_message.Message):
    __slots__ = ("channel_id", "listener_id", "msg")
    CHANNEL_ID_FIELD_NUMBER: _ClassVar[int]
    LISTENER_ID_FIELD_NUMBER: _ClassVar[int]
    MSG_FIELD_NUMBER: _ClassVar[int]
    channel_id: str
    listener_id: str
    msg: Message
    def __init__(self, channel_id: _Optional[str] = ..., listener_id: _Optional[str] = ..., msg: _Optional[_Union[Message, _Mapping]] = ...) -> None: ...

class Event(_message.Message):
    __slots__ = ("event", "retry", "data", "id")
    EVENT_FIELD_NUMBER: _ClassVar[int]
    RETRY_FIELD_NUMBER: _ClassVar[int]
    DATA_FIELD_NUMBER: _ClassVar[int]
    ID_FIELD_NUMBER: _ClassVar[int]
    event: str
    retry: int
    data: _struct_pb2.Value
    id: str
    def __init__(self, event: _Optional[str] = ..., retry: _Optional[int] = ..., data: _Optional[_Union[_struct_pb2.Value, _Mapping]] = ..., id: _Optional[str] = ...) -> None: ...

class State(_message.Message):
    __slots__ = ("channels",)
    class ChannelsEntry(_message.Message):
        __slots__ = ("key", "value")
        KEY_FIELD_NUMBER: _ClassVar[int]
        VALUE_FIELD_NUMBER: _ClassVar[int]
        key: str
        value: ListenerIds
        def __init__(self, key: _Optional[str] = ..., value: _Optional[_Union[ListenerIds, _Mapping]] = ...) -> None: ...
    CHANNELS_FIELD_NUMBER: _ClassVar[int]
    channels: _containers.MessageMap[str, ListenerIds]
    def __init__(self, channels: _Optional[_Mapping[str, ListenerIds]] = ...) -> None: ...

class ListenerIds(_message.Message):
    __slots__ = ("listener_ids",)
    LISTENER_IDS_FIELD_NUMBER: _ClassVar[int]
    listener_ids: _containers.RepeatedScalarFieldContainer[str]
    def __init__(self, listener_ids: _Optional[_Iterable[str]] = ...) -> None: ...
