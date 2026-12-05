from collections.abc import Awaitable
from typing import Protocol

from aiogram.types import Message, User


class MessageCallback(Protocol):
    """Callback delivered to a handler after the middleware checks its message and data."""

    @property
    def data(self) -> str: ...

    @property
    def from_user(self) -> User: ...

    @property
    def message(self) -> Message: ...

    def answer(
        self, text: str | None = None, show_alert: bool | None = None
    ) -> Awaitable[bool]: ...
