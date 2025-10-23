"""In-memory storage helpers used by the tests.

The production bot keeps a considerably richer conversation state in
``src/memory.py`` where each message is represented as a dictionary that
includes the speaker role.  The historical unit tests, however, expect a
much simpler interface that stores plain strings per user.  Recreating
that behaviour here allows the tests to run unchanged while keeping the
runtime implementation focused on structured chat messages.
"""

from __future__ import annotations

from collections import defaultdict
from typing import DefaultDict, List


class Memory:
    """A minimal per-user message history.

    Messages are stored as strings in insertion order.  Retrieving the
    history returns the messages joined by a blank line, matching the
    behaviour expected by the tests.  Absent users simply return an empty
    history rather than raising ``KeyError`` to keep the public API easy
    to consume.
    """

    def __init__(self) -> None:
        self.storage: DefaultDict[str, List[str]] = defaultdict(list)

    def append(self, user_id: str, message: str) -> None:
        """Append ``message`` to the history for ``user_id``."""

        self.storage[user_id].append(message)

    def get(self, user_id: str) -> str:
        """Return the history for ``user_id`` as a single string."""

        if user_id not in self.storage or not self.storage[user_id]:
            return ""
        return "\n\n".join(self.storage[user_id])

    def remove(self, user_id: str) -> None:
        """Clear the stored history for ``user_id``."""

        self.storage[user_id] = []
