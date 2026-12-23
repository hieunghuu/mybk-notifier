import hashlib
import hmac
import secrets
import time

CODE_LIFETIME_SECONDS = 60
COOKIE_NAME = "hcmut_whisperer"


class Access:
    """One-time links for the browser, signed with a key only this user can read."""

    def __init__(self, key: bytes) -> None:
        self._key = key
        self._used_codes: set[str] = set()

    def create_code(self) -> str:
        payload = f"{int(time.time())}.{secrets.token_hex(8)}"
        return f"{payload}.{self._sign('code:' + payload)}"

    def redeem_code(self, code: str) -> bool:
        payload, _, signature = code.rpartition(".")
        if not hmac.compare_digest(signature.encode(), self._sign("code:" + payload).encode()):
            return False
        created_at = int(payload.partition(".")[0])
        if code in self._used_codes or time.time() - created_at > CODE_LIFETIME_SECONDS:
            return False
        self._used_codes.add(code)
        return True

    @property
    def cookie_value(self) -> str:
        return self._sign("cookie")

    def is_valid_cookie(self, value: str | None) -> bool:
        return value is not None and hmac.compare_digest(value.encode(), self.cookie_value.encode())

    @property
    def mcp_token(self) -> str:
        return self._sign("mcp")

    def is_valid_mcp_header(self, value: str | None) -> bool:
        expected = f"Bearer {self.mcp_token}"
        return value is not None and hmac.compare_digest(value.encode(), expected.encode())

    def _sign(self, text: str) -> str:
        return hmac.new(self._key, text.encode(), hashlib.sha256).hexdigest()
