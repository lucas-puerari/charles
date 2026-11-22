"""Fast actions through ``ntn``, as you: change a task's status, reply in a comment thread."""

import json

from charles.integrations import runner


def set_status(page_id: object, status: str, *, prop: str, prop_type: str) -> None:
    """Set the ``prop`` property (of type ``status`` or ``select``) of the page to ``status``."""
    body = {"properties": {prop: {prop_type: {"name": status}}}}
    runner.run_json(["ntn", "api", f"/v1/pages/{page_id}", "-X", "PATCH", "-d", "@-"], stdin=json.dumps(body))


def reply(discussion_id: object, text: str) -> None:
    """Add ``text`` to the comment thread."""
    body = {"discussion_id": discussion_id, "rich_text": [{"text": {"content": text}}]}
    runner.run_json(["ntn", "api", "/v1/comments", "-X", "POST", "-d", "@-"], stdin=json.dumps(body))
