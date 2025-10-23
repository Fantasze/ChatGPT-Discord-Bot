"""Utility modules used by the unit tests.

This package intentionally mirrors the public surface of the original
`utils` helpers that shipped with the project.  The production code in
`src/` has since evolved, but the tests – which are designed to exercise
these helpers in isolation – still rely on the simpler APIs.  Providing
light‑weight shims here keeps the tests focused on their intended
behaviour without forcing invasive changes to the main application.
"""

__all__ = ["memory", "models"]
