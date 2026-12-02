"""Felt: a zero-dependency platform for private browser game nights.

``felt`` is the shared platform: HTTP + WebSocket server, rooms with codes,
host controls, presence, chat and persistence. Each game lives in
``games/<name>`` and plugs in by subclassing ``felt.room.BaseRoom``.
"""
