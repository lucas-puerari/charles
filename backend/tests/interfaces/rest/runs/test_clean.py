"""A review that found nothing to report (``charles review-clean``): Approve is offered while the head is unchanged."""

from charles.core.clock import now
from charles.modules.inbox.domain.model import AttentionItem
from charles.modules.tasks.domain.model import Task

SHA = "0123456789abcdef0123456789abcdef01234567"
OTHER = "f" * 40


def add_item(database, kind="review_requested", head=SHA):
    with database.session() as db:
        item = AttentionItem(
            source="gitlab",
            kind=kind,
            fingerprint=f"{kind}-{head}",
            title="feat: x",
            url="https://gl/g/p/-/merge_requests/3",
            state="open",
            payload={"ref": "g/p!3", "head_sha": head},
            first_seen_at=now(),
            updated_at=now(),
        )
        db.add(item)
        db.flush()
        return item.id


def add_run(database, item_id, status="running"):
    with database.session() as db:
        run = Task(
            title="Review",
            prompt="p",
            project_dir="/work",
            status=status,
            source_item_id=item_id,
            created_at=now(),
            updated_at=now(),
        )
        db.add(run)
        db.flush()
        return run.id


def set_status(database, run_id, status):
    with database.session() as db:
        db.get(Task, run_id).status = status


def inbox_item(client, item_id):
    return next(i for i in client.get("/api/inbox").json()["items"] if i["id"] == item_id)


def test_a_clean_review_marks_the_item_while_its_head_is_the_reviewed_commit(client, database):
    item_id = add_item(database)
    run_id = add_run(database, item_id)
    assert client.post(f"/api/runs/{run_id}/clean", json={"sha": SHA}).status_code == 204
    assert inbox_item(client, item_id)["review_clean"] is False  # still running: it may yet fail
    set_status(database, run_id, "done")
    assert inbox_item(client, item_id)["review_clean"] is True
    with database.session() as db:
        db.get(AttentionItem, item_id).payload = {"ref": "g/p!3", "head_sha": OTHER}  # a new push
    assert inbox_item(client, item_id)["review_clean"] is False


def test_only_a_running_review_of_a_merge_request_can_be_marked_clean(client, database):
    assert client.post("/api/runs/999/clean", json={"sha": SHA}).status_code == 404
    assert client.post(f"/api/runs/{add_run(database, None)}/clean", json={"sha": SHA}).status_code == 400
    other = add_item(database, kind="checks_failed")
    assert client.post(f"/api/runs/{add_run(database, other)}/clean", json={"sha": SHA}).status_code == 400
    review = add_item(database, head=OTHER)
    assert client.post(f"/api/runs/{add_run(database, review)}/clean", json={"sha": "abc"}).status_code == 422
    ended = add_run(database, review, status="done")
    assert client.post(f"/api/runs/{ended}/clean", json={"sha": SHA}).status_code == 409
