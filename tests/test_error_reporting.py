import asyncio
import logging
from traceback import format_exception
from types import ModuleType, SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from aiogram.exceptions import ClientDecodeError, TelegramBadRequest
from aiogram.methods import GetUpdates, SendMessage

PRIVATE_CONTENT = "Private test message"


def test_polling_decode_failure_omits_response_content(
    handler_modules: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tgbot.data.loader import bot

    failure = ClientDecodeError(
        "Failed to decode object", ValueError("Invalid update"), PRIVATE_CONTENT
    )
    monkeypatch.setattr(bot.session, "make_request", AsyncMock(side_effect=failure))

    with pytest.raises(RuntimeError, match="getUpdates failed \\(ClientDecodeError\\)") as error:
        asyncio.run(bot(GetUpdates()))

    assert PRIVATE_CONTENT not in "".join(format_exception(error.value))


def test_unexpected_error_is_handled_and_logs_only_diagnostics(
    handler_modules: ModuleType, caplog: pytest.LogCaptureFixture
) -> None:
    errors = handler_modules.errors
    update = SimpleNamespace(update_id=1234, message={"text": PRIVATE_CONTENT})

    with pytest.raises(RuntimeError, match=PRIVATE_CONTENT) as error:
        raise RuntimeError(PRIVATE_CONTENT)
    with caplog.at_level(logging.ERROR, logger=errors.__name__):
        assert (
            asyncio.run(
                errors.errors_handler(SimpleNamespace(update=update, exception=error.value))
            )
            is True
        )

    assert "Update 1234 failed (RuntimeError)" in caplog.text
    assert "test_error_reporting.py:" in caplog.text
    assert PRIVATE_CONTENT not in caplog.text
    assert all(record.exc_info is None for record in caplog.records)


@pytest.mark.parametrize("callback", [False, True])
def test_format_error_does_not_repeat_the_update_or_exception_message(
    handler_modules: ModuleType, caplog: pytest.LogCaptureFixture, callback: bool
) -> None:
    errors = handler_modules.errors
    message = SimpleNamespace(text=PRIVATE_CONTENT, answer=AsyncMock())
    update = SimpleNamespace(
        update_id=1234,
        message=None if callback else message,
        callback_query=SimpleNamespace(message=message) if callback else None,
    )

    error = TelegramBadRequest(
        method=SendMessage(chat_id=1, text=PRIVATE_CONTENT),
        message=f"can't parse entities: {PRIVATE_CONTENT}",
    )
    with caplog.at_level(logging.WARNING, logger=errors.__name__):
        assert (
            asyncio.run(errors.errors_handler(SimpleNamespace(update=update, exception=error)))
            is True
        )

    message.answer.assert_awaited_once()
    assert PRIVATE_CONTENT not in message.answer.await_args_list[0].args[0]
    assert PRIVATE_CONTENT not in caplog.text
    assert "TelegramBadRequest" in caplog.text
