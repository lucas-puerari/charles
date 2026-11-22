"""Base Command type for command dispatch through the message bus."""


class Command:
    """Marker base class for every domain command: an intent, handled by exactly one handler."""
