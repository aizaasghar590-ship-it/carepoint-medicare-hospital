import base64
import json
import unittest

from fastapi import HTTPException

from app.main import _issue_token, _password_hash, _password_verify, _require_roles


class SecurityFoundationTests(unittest.TestCase):
    def test_password_hash_is_salted_and_verifiable(self):
        stored = _password_hash("a-long-test-password")
        self.assertTrue(stored.startswith("scrypt$"))
        self.assertNotIn("a-long-test-password", stored)
        self.assertTrue(_password_verify("a-long-test-password", stored))
        self.assertFalse(_password_verify("wrong-password", stored))

    def test_password_hash_uses_different_salts(self):
        self.assertNotEqual(_password_hash("same-password"), _password_hash("same-password"))

    def test_token_contains_expiry_and_role_claims(self):
        token = _issue_token({"id": "USR-TEST", "username": "test-admin", "role": "Super Admin"})
        header, payload, signature = token.split(".")
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        self.assertEqual(claims["sub"], "USR-TEST")
        self.assertEqual(claims["role"], "Super Admin")
        self.assertGreater(claims["exp"], claims["iat"])
        self.assertTrue(signature)

    def test_role_guard_rejects_non_admin(self):
        guard = _require_roles("Super Admin")
        with self.assertRaises(HTTPException) as raised:
            guard(user={"id": "USR-1", "role": "Doctor"})
        self.assertEqual(raised.exception.status_code, 403)


if __name__ == "__main__":
    unittest.main()
