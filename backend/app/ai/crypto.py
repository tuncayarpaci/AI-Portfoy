from __future__ import annotations

import base64
import hashlib
import hmac
import os
from pathlib import Path

_VERSION_PREFIX = "v1:"
_VERSION_BYTES = b"v1"
_SALT_LEN = 16
_NONCE_LEN = 16
_TAG_LEN = 32
_PBKDF2_ITERS = 60_000
_KEY_FILENAME = ".llm_secret.key"

_EPHEMERAL_MEMORY_KEY: bytes | None = None


class CryptoError(Exception):
    """Raised when secret decryption or integrity verification fails."""


def mask_api_key(raw: str) -> str:
    cleaned = (raw or "").strip()
    if len(cleaned) < 4:
        return "••••"
    return f"••••{cleaned[-4:]}"


def _read_or_create_key_file(db_path: str) -> bytes:
    global _EPHEMERAL_MEMORY_KEY
    if not db_path or db_path == ":memory:":
        if _EPHEMERAL_MEMORY_KEY is None:
            _EPHEMERAL_MEMORY_KEY = os.urandom(32)
        return _EPHEMERAL_MEMORY_KEY

    key_path = Path(db_path).parent / _KEY_FILENAME
    if key_path.exists():
        raw = key_path.read_bytes().strip()
        if len(raw) == 64:
            try:
                return bytes.fromhex(raw.decode("ascii"))
            except ValueError:
                pass
        if len(raw) >= 32:
            return raw[:32]
        return hashlib.sha256(raw).digest()

    key_path.parent.mkdir(parents=True, exist_ok=True)
    key_bytes = os.urandom(32)
    hex_data = key_bytes.hex().encode("ascii")
    # Create with restricted permissions where supported
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
    fd = os.open(str(key_path), flags, 0o600)
    try:
        os.write(fd, hex_data)
    finally:
        os.close(fd)
    try:
        os.chmod(key_path, 0o600)
    except OSError:
        pass
    return key_bytes


def resolve_encryption_key(
    *,
    database_path: str | None = None,
    env_key: str | None = None,
) -> bytes:
    candidate = (env_key if env_key is not None else os.environ.get("LLM_ENCRYPTION_KEY", "")).strip()
    if candidate:
        return hashlib.sha256(candidate.encode("utf-8")).digest()
    return _read_or_create_key_file(database_path or "")


def _derive_subkeys(master_key: bytes, salt: bytes) -> tuple[bytes, bytes]:
    derived = hashlib.pbkdf2_hmac("sha256", master_key, salt, _PBKDF2_ITERS, dklen=64)
    return derived[:32], derived[32:]


def _xor_ctr_stream(data: bytes, enc_key: bytes, nonce: bytes) -> bytes:
    out = bytearray(len(data))
    block_size = 32
    offset = 0
    counter = 0
    while offset < len(data):
        keystream = hashlib.sha256(enc_key + nonce + counter.to_bytes(4, "big")).digest()
        chunk = data[offset : offset + block_size]
        for i, b in enumerate(chunk):
            out[offset + i] = b ^ keystream[i]
        offset += block_size
        counter += 1
    return bytes(out)


def encrypt_secret(
    plaintext: str,
    *,
    database_path: str | None = None,
    env_key: str | None = None,
) -> str:
    if not isinstance(plaintext, str) or not plaintext:
        raise CryptoError("Şifrelenecek metin boş olamaz")

    master_key = resolve_encryption_key(database_path=database_path, env_key=env_key)
    salt = os.urandom(_SALT_LEN)
    nonce = os.urandom(_NONCE_LEN)
    enc_key, mac_key = _derive_subkeys(master_key, salt)

    pt_bytes = plaintext.encode("utf-8")
    ciphertext = _xor_ctr_stream(pt_bytes, enc_key, nonce)
    tag = hmac.new(mac_key, _VERSION_BYTES + salt + nonce + ciphertext, hashlib.sha256).digest()

    payload = salt + nonce + tag + ciphertext
    encoded = base64.urlsafe_b64encode(payload).decode("ascii")
    return f"{_VERSION_PREFIX}{encoded}"


def decrypt_secret(
    token: str,
    *,
    database_path: str | None = None,
    env_key: str | None = None,
) -> str:
    if not isinstance(token, str) or not token.startswith(_VERSION_PREFIX):
        raise CryptoError("Geçersiz şifreli veri formatı")

    b64_part = token[len(_VERSION_PREFIX) :]
    try:
        payload = base64.urlsafe_b64decode(b64_part.encode("ascii"))
    except Exception as exc:
        raise CryptoError("Şifreli veri çözülemedi (base64)") from exc

    min_len = _SALT_LEN + _NONCE_LEN + _TAG_LEN + 1
    if len(payload) < min_len:
        raise CryptoError("Şifreli veri eksik veya bozuk")

    salt = payload[:_SALT_LEN]
    nonce = payload[_SALT_LEN : _SALT_LEN + _NONCE_LEN]
    tag = payload[_SALT_LEN + _NONCE_LEN : _SALT_LEN + _NONCE_LEN + _TAG_LEN]
    ciphertext = payload[_SALT_LEN + _NONCE_LEN + _TAG_LEN :]

    master_key = resolve_encryption_key(database_path=database_path, env_key=env_key)
    enc_key, mac_key = _derive_subkeys(master_key, salt)

    expected_tag = hmac.new(mac_key, _VERSION_BYTES + salt + nonce + ciphertext, hashlib.sha256).digest()
    if not hmac.compare_digest(tag, expected_tag):
        raise CryptoError("Şifreli veri bütünlük doğrulaması başarısız")

    pt_bytes = _xor_ctr_stream(ciphertext, enc_key, nonce)
    try:
        return pt_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise CryptoError("Çözülen veri geçerli UTF-8 değil") from exc
