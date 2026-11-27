"""The transcript archive: chunks packed by the ingest, served back to the readers when the CLI's files are gone."""

from charles.modules.sessions.service import archive
from charles.modules.sessions.service.unit_of_work import SessionsUnitOfWork


def test_pack_and_unpack():
    assert archive.pack(b"", 5) is None
    chunk = archive.pack(b"line\n", 5)
    assert (chunk.start, chunk.end, chunk.raw_bytes) == (5, 10, 5)
    assert archive.unpack([chunk.data, archive.pack(b"more\n", 10).data]) == b"line\nmore\n"


def test_a_source_reads_only_what_was_archived(database):
    nothing = archive.Source(database, None)
    assert (nothing.stamp(), nothing.read(), nothing.head()) == (None, None, None)
    uow = SessionsUnitOfWork(database.session_factory)
    with uow:
        session = uow.repository.get_or_create("claude", "s1")
        uow.commit()
        session_id = session.id
    empty = archive.Source(database, session_id)
    assert (empty.stamp(), empty.read(), empty.head()) == (None, None, None)
    with uow:
        repo = uow.repository
        repo.add_transcript(repo.get_by_id(session_id), [archive.pack(b"a" * 10 + b"\n", 0), archive.pack(b"b\n", 11)])
        uow.commit()
    kept = archive.Source(database, session_id)
    assert kept.stamp() == (13, 13)
    assert kept.read() == b"a" * 10 + b"\nb\n"
    assert kept.head(4) == b"aaaa"  # the opening of the first chunk only
