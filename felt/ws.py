"""A small, strict RFC 6455 WebSocket implementation on asyncio streams.

Supports text/binary messages, fragmentation, ping/pong and the close
handshake, with a hard cap on message size. No extensions (no compression).
Used both by the server and by the integration tests (``connect``).
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import os
import struct

GUID = b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
OP_CONT, OP_TEXT, OP_BINARY, OP_CLOSE, OP_PING, OP_PONG = 0x0, 0x1, 0x2, 0x8, 0x9, 0xA


def accept_key(key: str) -> str:
    return base64.b64encode(hashlib.sha1(key.encode() + GUID).digest()).decode()


def handshake_response(headers: dict) -> bytes | None:
    """The 101 response for a valid upgrade request, or None if it's invalid."""
    key = headers.get("sec-websocket-key", "")
    if headers.get("sec-websocket-version") != "13":
        return None
    if "upgrade" not in headers.get("connection", "").lower():
        return None
    try:
        if len(base64.b64decode(key, validate=True)) != 16:
            return None
    except ValueError:
        return None
    return (
        "HTTP/1.1 101 Switching Protocols\r\n"
        "Upgrade: websocket\r\n"
        "Connection: Upgrade\r\n"
        f"Sec-WebSocket-Accept: {accept_key(key)}\r\n\r\n"
    ).encode()


def _xor(data: bytes, mask: bytes) -> bytes:
    n = len(data)
    if n == 0:
        return data
    full = (mask * (n // 4 + 1))[:n]
    return (int.from_bytes(data, "big") ^ int.from_bytes(full, "big")).to_bytes(n, "big")


def text_frame(text: str) -> bytes:
    """A complete server-to-client text frame (servers don't mask, so every
    peer can be sent the very same bytes)."""
    payload = text.encode("utf-8")
    n = len(payload)
    if n < 126:
        head = bytes([0x80 | OP_TEXT, n])
    elif n < 1 << 16:
        head = struct.pack("!BBH", 0x80 | OP_TEXT, 126, n)
    else:
        head = struct.pack("!BBQ", 0x80 | OP_TEXT, 127, n)
    return head + payload


class WebSocket:
    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter, *,
                 client: bool = False, max_size: int = 1 << 16):
        self.reader = reader
        self.writer = writer
        self.client = client
        self.max_size = max_size
        self.closed = False
        self.on_pong = None
        self._close_sent = False

    def _frame(self, opcode: int, payload: bytes) -> bytes:
        head = bytearray([0x80 | opcode])
        mask_bit = 0x80 if self.client else 0
        n = len(payload)
        if n < 126:
            head.append(mask_bit | n)
        elif n < 1 << 16:
            head.append(mask_bit | 126)
            head += struct.pack("!H", n)
        else:
            head.append(mask_bit | 127)
            head += struct.pack("!Q", n)
        if self.client:
            mask = os.urandom(4)
            head += mask
            payload = _xor(payload, mask)
        return bytes(head) + payload

    async def _write(self, data: bytes) -> None:
        if self.closed:
            raise ConnectionError("websocket is closed")
        self.writer.write(data)
        await self.writer.drain()

    async def send(self, text: str) -> None:
        await self._write(self._frame(OP_TEXT, text.encode("utf-8")))

    async def send_frame(self, frame: bytes) -> None:
        """Send a frame built once by ``text_frame`` and shared by many peers."""
        await self._write(frame)

    def buffered(self) -> int:
        """Bytes written but not yet taken by the network."""
        transport = self.writer.transport
        return transport.get_write_buffer_size() if transport else 0

    async def ping(self, data: bytes = b"") -> None:
        await self._write(self._frame(OP_PING, data))

    def ping_nowait(self) -> int:
        """Queue a ping without waiting on the socket. Returns the bytes still
        buffered for this peer (a large number means the peer isn't reading)."""
        if self.closed:
            return 0
        self.writer.write(self._frame(OP_PING, b""))
        return self.buffered()

    async def close(self, code: int = 1000, reason: str = "") -> None:
        if not self._close_sent and not self.closed:
            self._close_sent = True
            try:
                await self._write(self._frame(OP_CLOSE, struct.pack("!H", code) + reason.encode()[:120]))
            except Exception:
                pass
        self._abort()

    def _abort(self) -> None:
        self.closed = True
        try:
            self.writer.close()
        except Exception:
            pass

    async def _fail(self, code: int) -> None:
        await self.close(code)

    async def recv(self) -> str | None:
        """Next text message, or None once the connection is closed."""
        fragments: list[bytes] = []
        frag_op = None
        total = 0
        try:
            while True:
                b1, b2 = await self.reader.readexactly(2)
                fin, op, masked, n = b1 & 0x80, b1 & 0x0F, b2 & 0x80, b2 & 0x7F
                if b1 & 0x70 or bool(masked) == self.client:
                    await self._fail(1002)  # reserved bits, or wrong masking direction
                    return None
                if n == 126:
                    n = struct.unpack("!H", await self.reader.readexactly(2))[0]
                elif n == 127:
                    n = struct.unpack("!Q", await self.reader.readexactly(8))[0]
                if op >= 0x8:
                    if not fin or n > 125:
                        await self._fail(1002)
                        return None
                elif total + n > self.max_size:
                    await self._fail(1009)
                    return None
                mask = await self.reader.readexactly(4) if masked else None
                payload = await self.reader.readexactly(n)
                if mask:
                    payload = _xor(payload, mask)

                if op == OP_PING:
                    try:
                        await self._write(self._frame(OP_PONG, payload))
                    except Exception:
                        return None
                    continue
                if op == OP_PONG:
                    if self.on_pong:
                        self.on_pong()
                    continue
                if op == OP_CLOSE:
                    if not self._close_sent:
                        self._close_sent = True
                        try:
                            await self._write(self._frame(OP_CLOSE, payload[:2]))
                        except Exception:
                            pass
                    self._abort()
                    return None
                if op == OP_CONT:
                    if frag_op is None:
                        await self._fail(1002)
                        return None
                    fragments.append(payload)
                    total += n
                elif op in (OP_TEXT, OP_BINARY):
                    if frag_op is not None:
                        await self._fail(1002)
                        return None
                    frag_op, fragments, total = op, [payload], n
                else:
                    await self._fail(1002)
                    return None
                if fin:
                    data = b"".join(fragments)
                    op_done, frag_op, fragments, total = frag_op, None, [], 0
                    if op_done == OP_TEXT:
                        try:
                            return data.decode("utf-8")
                        except UnicodeDecodeError:
                            await self._fail(1007)
                            return None
                    # Binary messages aren't part of our protocol; ignore them.
        except (asyncio.IncompleteReadError, ConnectionError, OSError):
            self._abort()
            return None


async def connect(host: str, port: int, path: str = "/ws", max_size: int = 1 << 20) -> WebSocket:
    """Open a client connection (used by tests and tooling)."""
    reader, writer = await asyncio.open_connection(host, port)
    key = base64.b64encode(os.urandom(16)).decode()
    writer.write((
        f"GET {path} HTTP/1.1\r\nHost: {host}:{port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
        f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n"
    ).encode())
    await writer.drain()
    head = await reader.readuntil(b"\r\n\r\n")
    lines = head.decode("latin-1").split("\r\n")
    if " 101 " not in lines[0] + " ":
        writer.close()
        raise ConnectionError(f"upgrade refused: {lines[0]}")
    headers = {k.strip().lower(): v.strip() for k, _, v in (ln.partition(":") for ln in lines[1:] if ln)}
    if headers.get("sec-websocket-accept") != accept_key(key):
        writer.close()
        raise ConnectionError("bad Sec-WebSocket-Accept")
    return WebSocket(reader, writer, client=True, max_size=max_size)
