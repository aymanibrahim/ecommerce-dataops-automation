"""Provider-independent local automation layer."""

from .events import EVENT_TYPES, Event, create_event

__all__ = ["EVENT_TYPES", "Event", "create_event"]
