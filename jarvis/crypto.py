"""Passphrase encryption for stored text (needs the 'cryptography' package)."""
import base64
import os


class CryptoError(Exception):
    pass


class Cipher:
    MARK = "\x01enc:"

    def __init__(self, passphrase: str, salt: bytes):
        try:
            from cryptography.fernet import Fernet
            from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
        except ImportError:
            raise CryptoError("encryption needs the 'cryptography' package")
        if len(passphrase) < 8:
            raise CryptoError("passphrase must have at least 8 characters")
        key = Scrypt(salt=salt, length=32, n=2**15, r=8, p=1).derive(passphrase.encode())
        self._fernet = Fernet(base64.urlsafe_b64encode(key))

    def encrypt(self, text: str) -> str:
        return self.MARK + self._fernet.encrypt(text.encode()).decode()

    def decrypt(self, value: str) -> str:
        if not value.startswith(self.MARK):
            return value
        from cryptography.fernet import InvalidToken
        try:
            return self._fernet.decrypt(value[len(self.MARK):].encode()).decode()
        except InvalidToken:
            raise CryptoError("wrong passphrase or damaged data")


def new_salt() -> bytes:
    return os.urandom(16)
