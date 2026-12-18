import logging
import re

SECRET_PATTERNS = [
    re.compile(r"(AIza[0-9A-Za-z_\-]{20,})"),
    re.compile(r"(gsk_[0-9A-Za-z_\-]{20,})"),
    re.compile(r"(sk-or-v1-[0-9A-Za-z_\-]{20,})"),
    re.compile(r"(hf_[0-9A-Za-z_\-]{20,})"),
    re.compile(r"(nvapi-[0-9A-Za-z_\-]{20,})"),
    re.compile(r"(Bearer\s+[0-9A-Za-z_\-\.]{16,})", re.IGNORECASE),
]


class SecretRedactingFilter(logging.Filter):
    """Prevents accidental leakage of provider API keys or bearer tokens in logs."""

    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        redacted = msg
        for pattern in SECRET_PATTERNS:
            redacted = pattern.sub("[REDACTED_SECRET]", redacted)
        if redacted != msg:
            record.msg = redacted
            record.args = ()
        return True


def get_logger(name: str) -> logging.Logger:
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        formatter = logging.Formatter(
            "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
        )
        handler.setFormatter(formatter)
        handler.addFilter(SecretRedactingFilter())
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    return logger
