"""WebSocket client for the mui Board service (muiboard.service on the Board, port 6056)."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Callable
from typing import Any

import aiohttp

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession

_LOGGER = logging.getLogger(__name__)

RECONNECT_S = 5


async def async_fetch_hello(hass: HomeAssistant, host: str, port: int) -> dict:
    """Connect once and return the board's hello (for the config flow)."""
    session = async_get_clientsession(hass)
    async with asyncio.timeout(10):
        async with session.ws_connect(f"ws://{host}:{port}") as ws:
            msg = await ws.receive_json()
    if msg.get("type") != "hello":
        raise ValueError(f"unexpected first message {msg.get('type')!r}")
    return msg


class MuiBoardClient:
    """Keeps a connection to the board, reconnecting forever, and fans messages out."""

    def __init__(self, hass: HomeAssistant, host: str, port: int) -> None:
        self.hass = hass
        self.host = host
        self.port = port
        self.connected = False
        self.device: dict[str, Any] = {}
        self.config: dict[str, Any] = {}
        self.assist: dict[str, Any] = {}
        self._ws: aiohttp.ClientWebSocketResponse | None = None
        self._listeners: list[Callable[[dict], None]] = []
        self._on_connect: Callable[[], Any] | None = None
        self._stopped = False
        self.message = ""  # the "Message" text entity's value, shown by the button

    @callback
    def add_listener(self, cb: Callable[[dict], None]) -> Callable[[], None]:
        """cb(msg) for every message and with {"type": "connection"} on (dis)connect."""
        self._listeners.append(cb)
        return lambda: self._listeners.remove(cb)

    def set_on_connect(self, cb: Callable[[], Any]) -> None:
        self._on_connect = cb

    def _notify(self, msg: dict) -> None:
        for cb in list(self._listeners):
            cb(msg)

    async def run(self) -> None:
        session = async_get_clientsession(self.hass)
        url = f"ws://{self.host}:{self.port}"
        while not self._stopped:
            try:
                async with session.ws_connect(url, heartbeat=30) as ws:
                    self._ws = ws
                    async for msg in ws:
                        if msg.type == aiohttp.WSMsgType.TEXT:
                            await self._handle(json.loads(msg.data))
                        elif msg.type in (aiohttp.WSMsgType.CLOSED, aiohttp.WSMsgType.ERROR):
                            break
            except (aiohttp.ClientError, OSError, asyncio.TimeoutError, ValueError) as err:
                _LOGGER.debug("mui Board %s: %s", url, err)
            finally:
                self._ws = None
                if self.connected:
                    self.connected = False
                    _LOGGER.info("mui Board %s disconnected", self.host)
                    self._notify({"type": "connection"})
            if not self._stopped:
                await asyncio.sleep(RECONNECT_S)

    async def stop(self) -> None:
        self._stopped = True
        if self._ws is not None:
            await self._ws.close()

    async def _handle(self, msg: dict) -> None:
        t = msg.get("type")
        if t == "hello":
            self.device = msg.get("device", {})
            self.config = msg.get("config", {})
            self.assist = msg.get("assist", {})
            self.connected = True
            _LOGGER.info("mui Board %s connected (version %s)", self.host, self.device.get("version"))
            if self._on_connect:
                await self._on_connect()
            self._notify({"type": "connection"})
        elif t == "config":
            self.config = msg.get("config", {})
        elif t == "assist":
            self.assist = msg.get("state", {})
        self._notify(msg)

    async def send(self, msg: dict) -> None:
        if self._ws is None:
            _LOGGER.warning("mui Board %s not connected, dropped %s", self.host, msg.get("type"))
            return
        await self._ws.send_json(msg)

    async def set_actions(self, actions: dict[str, str]) -> None:
        await self.send({"type": "set_actions", "actions": actions})

    async def set_brightness(self, brightness: int) -> None:
        await self.send({"type": "set_brightness", "brightness": brightness})

    async def set_volume(self, volume: int) -> None:
        await self.send({"type": "set_volume", "volume": volume})

    async def show_text(self, text: str, seconds: float) -> None:
        await self.send({"type": "show_text", "text": text, "seconds": seconds})
