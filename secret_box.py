"""Oturum çerezine yazılan gizli değerleri şifreler."""

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken


class SecretBox:
    def __init__(self, secret_key):
        digest = hashlib.sha256(b'bybit-oturum:' + str(secret_key).encode()).digest()
        self._fernet = Fernet(base64.urlsafe_b64encode(digest))

    def seal(self, value):
        return self._fernet.encrypt(value.encode()).decode()

    def open(self, token):
        if not token:
            return None
        try:
            return self._fernet.decrypt(token.encode()).decode()
        except InvalidToken:
            return None
