import asyncio
from types import ModuleType, SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from aiogram.types import UserProfilePhotos


@pytest.mark.parametrize(
    ("module_name", "handler", "callback_data", "keyboard"),
    [
        ("profiles", "profile", "profile", "profile_kb"),
        ("profiles", "user_profile", "user_profile:42", "profile_user_kb"),
        ("admin", "admin_user", "admin_user:42", "admin_user_kb"),
    ],
)
def test_profile_opens_without_a_telegram_photo(
    handler_modules: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    module_name: str,
    handler: str,
    callback_data: str,
    keyboard: str,
) -> None:
    handlers = getattr(handler_modules, module_name)
    get_photos = AsyncMock(return_value=UserProfilePhotos(total_count=0, photos=[]))
    send_photo = AsyncMock()
    user = {
        "id": 42,
        "username": "alice",
        "total_buy": 0,
        "total_buy_sum": 0,
        "total_sell": 0,
        "total_sell_sum": 0,
    }
    call = SimpleNamespace(
        data=callback_data,
        from_user=SimpleNamespace(
            id=42,
            username="alice",
            mention_html=lambda **_: "alice",
            get_profile_photos=get_photos,
        ),
        message=SimpleNamespace(delete=AsyncMock()),
    )
    state = SimpleNamespace(clear=AsyncMock())
    monkeypatch.setattr(handlers, "db", SimpleNamespace(get_user=AsyncMock(return_value=user)))
    monkeypatch.setattr(handlers, "get_rate", AsyncMock(return_value=0))
    if module_name == "admin":
        monkeypatch.setattr(handlers, "get_admins", lambda: (42,))
    monkeypatch.setattr(handlers, keyboard, AsyncMock(return_value=None))
    monkeypatch.setattr(
        handlers, "bot", SimpleNamespace(get_user_profile_photos=get_photos, send_photo=send_photo)
    )

    asyncio.run(getattr(handlers, handler)(call, state))

    send_photo.assert_awaited_once()
    sent_call = send_photo.await_args
    assert sent_call is not None
    assert sent_call.kwargs["photo"]
