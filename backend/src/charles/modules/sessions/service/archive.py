"""The archive of sessions' transcripts: their sources as the CLIs wrote them, zstd-compressed, in the database.

The CLIs delete their own files after a while (Claude Code after 30 days), so Charles keeps a copy: the ingest
archives each block of a transcript it reads (``ApplySessionDelta.chunk``), in the transaction that moves its cursor.
Kept raw rather than parsed: a parser fixed later reads the whole history again.
"""

import zstandard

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
