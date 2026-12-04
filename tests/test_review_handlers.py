import asyncio
from decimal import Decimal
from types import ModuleType, SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from tgbot.keyboards.profiles import profile_user_kb


def review_callback(data: str) -> SimpleNamespace:
    return SimpleNamespace(
        data=data,
        answer=AsyncMock(),
        message=SimpleNamespace(answer=AsyncMock(), delete=AsyncMock(), edit_text=AsyncMock()),
    )


def review_db(monkeypatch: pytest.MonkeyPatch, handlers: ModuleType, reviews: list[dict]):
    get_reviews = AsyncMock(return_value=reviews)
    get_user = AsyncMock(return_value={"username": "alice"})
    monkeypatch.setattr(
        handlers, "db", SimpleNamespace(get_user=get_user, user_feedback=get_reviews)
    )
    return get_reviews


def test_profile_button_opens_reviews(handler_modules: ModuleType, monkeypatch: pytest.MonkeyPatch):
    handlers = handler_modules.reviews
    keyboard = asyncio.run(profile_user_kb(42))
    button = next(
        button
        for row in keyboard.inline_keyboard
        for button in row
        if "View reviews" in button.text
    )
    call = review_callback(button.callback_data)
    state = SimpleNamespace(finish=AsyncMock())
    get_reviews = review_db(
        monkeypatch, handlers, [{"text": "Fast & <friendly>", "rate": Decimal("4.5")}]
    )

    asyncio.run(handlers.open_feedback(call, state))

    get_reviews.assert_awaited_once_with(42)
    text, kwargs = call.message.answer.await_args
    assert "4.5/5" in text[0]
    assert "Fast &amp; &lt;friendly&gt;" in text[0]
    assert any(
        button.callback_data == "user_profile:42"
        for row in kwargs["reply_markup"].inline_keyboard
        for button in row
    )


def test_profile_without_reviews_shows_empty_state(
    handler_modules: ModuleType, monkeypatch: pytest.MonkeyPatch
):
    handlers = handler_modules.reviews
    call = review_callback("open_feedback:42")
    state = SimpleNamespace(finish=AsyncMock())
    review_db(monkeypatch, handlers, [])

    asyncio.run(handlers.open_feedback(call, state))

    assert "No reviews yet." in call.message.answer.await_args.args[0]


def test_long_review_is_readable_across_pages(
    handler_modules: ModuleType, monkeypatch: pytest.MonkeyPatch
):
    handlers = handler_modules.reviews
    text = "А" * 2100 + "Б" * 2100
    first_page = review_callback("open_feedback:42")
    state = SimpleNamespace(finish=AsyncMock())
    review_db(monkeypatch, handlers, [{"text": text, "rate": Decimal("5")}])

    asyncio.run(handlers.open_feedback(first_page, state))
    first = first_page.message.answer.await_args
    next_button = next(
        button
        for row in first.kwargs["reply_markup"].inline_keyboard
        for button in row
        if button.callback_data.startswith("open_feedback:")
    )
    next_page = review_callback(next_button.callback_data)
    asyncio.run(handlers.open_feedback(next_page, state))
    second = next_page.message.edit_text.await_args

    assert "Б" in second.args[0]
    assert "".join(char for char in first.args[0] + second.args[0] if char in "АБ") == text


def test_invalid_review_page_keeps_current_message(
    handler_modules: ModuleType, monkeypatch: pytest.MonkeyPatch
):
    handlers = handler_modules.reviews
    call = review_callback("open_feedback:42:99")
    state = SimpleNamespace(finish=AsyncMock())
    review_db(monkeypatch, handlers, [{"text": "Good", "rate": Decimal("5")}])

    asyncio.run(handlers.open_feedback(call, state))

    call.answer.assert_awaited_once_with("This review page is unavailable.", show_alert=True)
    call.message.delete.assert_not_awaited()
    call.message.edit_text.assert_not_awaited()
