"""Identify credential and personal-data patterns at chat boundaries."""

import re

from backend.app.trade_chat_amounts import normalized


PRIVATE_TEXT = re.compile(
    r"\b(?:mat\s*khau|password|passphrase|api[\s_-]*key|access[\s_-]*token|"
    r"refresh[\s_-]*token|client[\s_-]*secret|jwt[\s_-]*secret|bearer|otp|"
    r"cccd|cmnd|can cuoc|ho chieu|passport|so tai khoan|ma pin|"
    r"ho va ten|ten (?:toi|minh) la|(?:toi|minh) (?:co )?ten|dia chi|"
    r"o (?:duong|pho|so nha)|(?:giao|hen|gap) (?:o|tai) (?:duong|pho|so nha))\b"
    r"|\b(?:gsk_|sk-|gh[pousr]_|eyj[\w-]+\.)[\w.-]+"
    r"|\b[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}\b"
    r"|(?:\b0|\+84[\s.-]*)\d(?:[\s.-]*\d){8,9}\b"
    r"|\b\d{12,}\b|https?://|-----begin [a-z ]*private key",
)
REMOVED = "[Đã ẩn nội dung có thể chứa thông tin nhạy cảm]"


def contains_private_text(value: str) -> bool:
    return bool(PRIVATE_TEXT.search(normalized(value)))
