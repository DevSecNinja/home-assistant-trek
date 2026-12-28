"""Read-only to-do lists for the TREK integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.todo.const import TodoItemStatus
from homeassistant.components.todo.entity import TodoItem, TodoListEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import ChecklistItem, TripDetail
from .data import TrekConfigEntry
from .entity import TrekEntity
from .scopes import blocked_entity_keys

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True, slots=True)
class TrekTodoList:
    """Describes a checklist of the focus trip."""

    key: str
    items_fn: Callable[[TripDetail], tuple[ChecklistItem, ...] | None]


TODO_LISTS: tuple[TrekTodoList, ...] = (
    TrekTodoList(key="packing", items_fn=lambda detail: detail.packing),
    TrekTodoList(key="todos", items_fn=lambda detail: detail.todos),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TrekConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the lists the transport and TREK provide.

    Without a focus trip at the first refresh availability is unknown, so the
    lists are created (empty) as long as the transport supports extras and
    the credentials hold the list's scope.
    """
    runtime = entry.runtime_data
    if not runtime.client.supports_extras:
        return
    data = runtime.coordinator.data
    blocked = blocked_entity_keys(data.blocked_features)
    focus = data.focus
    async_add_entities(
        TrekTodoListEntity(entry, description)
        for description in TODO_LISTS
        if description.key not in blocked
        and (focus is None or description.items_fn(focus) is not None)
    )


def _to_item(item: ChecklistItem) -> TodoItem:
    return TodoItem(
        summary=item.name,
        uid=str(item.id),
        status=(
            TodoItemStatus.COMPLETED if item.checked else TodoItemStatus.NEEDS_ACTION
        ),
        due=item.due_date,
        description=item.description,
    )


class TrekTodoListEntity(TrekEntity, TodoListEntity):
    """A read-only checklist of the current or next trip."""

    def __init__(self, entry: TrekConfigEntry, description: TrekTodoList) -> None:
        """Initialise the list."""
        super().__init__(entry, description.key)
        self._description = description
        self._attr_translation_key = description.key

    @property
    def todo_items(self) -> list[TodoItem] | None:
        """Return the items, or ``None`` when there is no list to show."""
        if (focus := self.snapshot.focus) is None:
            return None
        if (items := self._description.items_fn(focus)) is None:
            return None
        return [_to_item(item) for item in items]
