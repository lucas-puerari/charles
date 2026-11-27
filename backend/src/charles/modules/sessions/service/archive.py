"""The archive of sessions' transcripts: their sources as the CLIs wrote them, zstd-compressed, in the database.

The CLIs delete their own files after a while (Claude Code after 30 days), so Charles keeps a copy: the ingest
archives each block of a transcript it reads (``ApplySessionDelta.chunk``), in the transaction that moves its cursor.
Kept raw rather than parsed: a parser fixed later reads the whole history again.
"""

import io

import zstandard

from charles.database.engine import Database
from charles.modules.sessions import views
from charles.modules.sessions.domain.model import TranscriptChunk

LEVEL = 3
"""zstd's level: about 5x on the transcripts measured, fast enough to run on every ingest pass."""


def pack(raw: bytes, start: int) -> TranscriptChunk | None:
    """The bytes of a source from ``start``, compressed; ``None`` when there are none."""
    if not raw:
        return None
    data = zstandard.ZstdCompressor(level=LEVEL).compress(raw)
    return TranscriptChunk(start=start, end=start + len(raw), raw_bytes=len(raw), data=data)


def unpack(chunks: list[bytes]) -> bytes:
    """The source bytes of compressed chunks, in their order."""
    decompressor = zstandard.ZstdDecompressor()
    return b"".join(decompressor.decompress(c) for c in chunks)


class Source:
    """A session's archived transcript, loaded from the database only when a reader falls back on it.

    Each method opens its own short read: a reader holds no transaction while it parses.
    """

    def __init__(self, database: Database, session_id: int | None) -> None:
        """The archive of session ``session_id`` (``None``: a session not known, so nothing archived)."""
        self.database, self.session_id = database, session_id

    def stamp(self) -> tuple[int, int] | None:
        """Changes whenever the archive does (see ``views.transcript_stamp``); ``None`` when nothing is archived."""
        if self.session_id is None:
            return None
        with self.database.session() as db:
            return views.transcript_stamp(db, self.session_id)

    def read(self) -> bytes | None:
        """The whole archived source, uncompressed; ``None`` when nothing is archived."""
        if self.session_id is None:
            return None
        with self.database.session() as db:
            kept = views.transcript(db, self.session_id)
        return None if kept is None else unpack(kept.chunks)

    def head(self, limit: int = 2 * 1024 * 1024) -> bytes | None:
        """At most ``limit`` bytes from the start of the archived source; ``None`` when nothing is archived."""
        if self.session_id is None:
            return None
        with self.database.session() as db:
            first = views.transcript_head(db, self.session_id)
        if first is None:
            return None
        with zstandard.ZstdDecompressor().stream_reader(io.BytesIO(first)) as reader:
            return reader.read(limit)
