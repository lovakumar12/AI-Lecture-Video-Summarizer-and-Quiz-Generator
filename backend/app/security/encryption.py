import base64
import hashlib
from cryptography.fernet import Fernet, InvalidToken
from app.config import get_settings


def _build_fernet() -> Fernet:
    raw_key = get_settings().ENCRYPTION_MASTER_KEY.strip()
    try:
        # Accept valid 44-char base64 Fernet keys directly
        decoded = base64.urlsafe_b64decode(raw_key.encode("utf-8"))
        if len(decoded) == 32:
            return Fernet(raw_key.encode("utf-8"))
    except Exception:
        pass
    # Derive deterministic 32-byte Fernet key from passphrase
    digest = hashlib.sha256(raw_key.encode("utf-8")).digest()
    fernet_key = base64.urlsafe_b64encode(digest)
    return Fernet(fernet_key)


def encrypt_secret(plaintext: str) -> str:
    if not plaintext:
        return ""
    f = _build_fernet()
    return f.encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_secret(ciphertext: str) -> str:
    if not ciphertext:
        return ""
    f = _build_fernet()
    try:
        return f.decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("Unable to decrypt stored API key. Check ENCRYPTION_MASTER_KEY.") from exc


def mask_secret(plaintext: str) -> str:
    if not plaintext:
        return ""
    clean = plaintext.strip()
    if len(clean) <= 8:
        return "•" * len(clean)
    prefix = clean[:4]
    suffix = clean[-4:]
    return f"{prefix}{'•' * 8}{suffix}"
