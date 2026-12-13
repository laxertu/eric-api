import json
import traceback
from typing import AsyncIterable

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sse_starlette.sse import EventSourceResponse

from eric_sse.exception import InvalidChannelException, InvalidConnectionException, ItemNotFound

from eric_api_core import channels
from eric_api_core.bootstrap import bootstrap
from eric_api_core.logging import logger
from eric_api_core.model import MessageDto

bootstrap()

app = FastAPI()


@app.exception_handler(Exception)
async def exception_handler(request: Request, exc: Exception):
    logger.error(f"{request.url}\n{exc}\n{traceback.format_exc()}")

    return JSONResponse(
        status_code=500,
        content={"message": f"Unknown error"},
    )


@app.exception_handler(InvalidChannelException)
@app.exception_handler(InvalidConnectionException)
async def exception_handler(request: Request, exc: Exception):
    return JSONResponse(
        status_code=400,
        content={"message": repr(exc)},
    )

@app.exception_handler(ItemNotFound)
async def exception_handler(request: Request, exc: Exception):
    logger.error(f"Item not found {exc}")
    return JSONResponse(
        status_code=404,
        content={"message": repr(exc)},
    )


@app.get("/channels")
async def get_channels(request: Request):
    """
    Returns a list of all channels ids
    """
    return channels.get_channel_ids()


@app.post("/channel/create")
async def create(channel_id: str | None = None):
    """
    Creates a new channel. Optionally, a channel id can be provided.
    """
    return {"channel_id": channels.create_channel(channel_id).id}


@app.post("/subscribe")
async def subscribe(channel_id: str) -> dict[str, str]:
    """
    Channel subscription endpoint. Returns id if listener created.
    """
    return {"listener_id": channels.subscribe(channel_id)}


@app.post("/broadcast")
async def broadcast(channel_id: str, msg: MessageDto):
    channels.get_channel(channel_id).broadcast(msg.to_message())
    return None


@app.post("/dispatch")
async def send(channel_id: str, listener_id: str, msg: MessageDto):
    channels.get_channel(channel_id).dispatch(listener_id, msg.to_message())


async def json_events(events: AsyncIterable[dict]) -> AsyncIterable[dict]:
    """SSE data is text: strings are sent as they are, any other payload as JSON"""
    async for event in events:
        data = event['data']
        yield {**event, 'data': data if isinstance(data, str) else json.dumps(data, ensure_ascii=False)}


@app.get("/stream/{channel_id:path}/{listener_id}")
async def stream(request: Request, channel_id: str, listener_id: str):
    """
    Opens a connection given a channel id and a listener id.

    Text payloads are sent as they are, any other payload as JSON.

    A bash monitor would be:

    ***wget -q -S -O - 127.0.0.1:8000/stream/{channel_id}/{listener_id} 2>&1***
    """
    channels.get_connection(channel_id, listener_id)
    # message_stream starts the listener itself
    return EventSourceResponse(json_events(channels.get_channel(channel_id).message_stream(listener_id)))


@app.delete("/listener/{channel_id:path}/{listener_id}")
async def delete_listener(channel_id: str, listener_id: str):
    channels.remove_listener(channel_id, listener_id)


@app.delete("/channel/{channel_id:path}")
async def delete_channel(channel_id: str):
    channels.delete_channel(channel_id)


@app.get("/")
async def root():
    return channels.get_state()
