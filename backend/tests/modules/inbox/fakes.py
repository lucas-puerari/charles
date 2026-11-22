"""In-memory inbox repository for handler tests."""

from collections.abc import Iterable

from charles.modules.inbox.domain.model import AttentionItem


class InMemoryItems:
    """The repository's interface over a list; ``add`` gives new items the next id."""

    def __init__(self, *items: AttentionItem) -> None:
        self.items = list(items)
        self.seen: dict[int, AttentionItem] = {}

    def _track(self, item: AttentionItem) -> AttentionItem:
        self.seen[id(item)] = item
        return item

    def get_by_id(self, item_id: int) -> AttentionItem | None:
        found = next((i for i in self.items if i.id == item_id), None)
        return None if found is None else self._track(found)

    def for_provider(self, provider_id: int) -> list[AttentionItem]:
        return [self._track(i) for i in self.items if i.provider_id == provider_id]

    def with_ids(self, item_ids: Iterable[int]) -> list[AttentionItem]:
        wanted = set(item_ids)
        return [self._track(i) for i in self.items if i.id in wanted]

    def add(self, item: AttentionItem) -> None:
        item.id = max((i.id or 0 for i in self.items), default=0) + 1
        self.items.append(self._track(item))

    def detach(self, item: AttentionItem) -> AttentionItem:
        return item
