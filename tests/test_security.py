"""安全能力测试：JWT、字段加密、openid 哈希、鉴权通道。

这些是上线硬伤的回归防线——任何一项退化都意味着明文凭证或明文 PII 重新出现。
"""
import os

os.environ.setdefault("AGENT_MOCK", "true")

import time
import unittest

import jwt
from cryptography.fernet import Fernet

from app.config import settings
from app.services import security


class TestJWT(unittest.TestCase):
    def setUp(self):
        self._old_secret = settings.JWT_SECRET
        settings.JWT_SECRET = "test-secret-" + "x" * 40

    def tearDown(self):
        settings.JWT_SECRET = self._old_secret

    def test_roundtrip(self):
        token = security.create_access_token(42)
        self.assertEqual(security.decode_access_token(token), 42)

    def test_token_is_not_plain_user_id(self):
        """核心回归：token 绝不能是明文 user_id。"""
        token = security.create_access_token(42)
        self.assertNotEqual(token, "42")
        self.assertGreater(len(token), 40)

    def test_tampered_signature_rejected(self):
        token = security.create_access_token(1)
        head, payload, sig = token.split(".")
        forged = f"{head}.{payload}.{'A' * len(sig)}"
        with self.assertRaises(security.SecurityError):
            security.decode_access_token(forged)

    def test_other_user_token_rejected(self):
        """用别人的密钥签的 token 必须无效。"""
        token = jwt.encode({"sub": "1"}, "attacker-secret-" + "y" * 40, algorithm="HS256")
        with self.assertRaises(security.SecurityError):
            security.decode_access_token(token)

    def test_expired_token_rejected(self):
        past = int(time.time()) - 10
        token = jwt.encode(
            {"sub": "1", "iat": past - 100, "exp": past},
            settings.JWT_SECRET,
            algorithm="HS256",
        )
        with self.assertRaises(security.SecurityError) as ctx:
            security.decode_access_token(token)
        self.assertIn("过期", str(ctx.exception))

    def test_missing_secret_refuses_to_sign(self):
        settings.JWT_SECRET = ""
        with self.assertRaises(security.SecurityError):
            security.create_access_token(1)


class TestFieldEncryption(unittest.TestCase):
    def setUp(self):
        self._old_key = settings.DATA_ENCRYPTION_KEY
        settings.DATA_ENCRYPTION_KEY = Fernet.generate_key().decode("ascii")

    def tearDown(self):
        settings.DATA_ENCRYPTION_KEY = self._old_key

    def test_ciphertext_hides_plaintext(self):
        plain = "张三 手机 13800000000 邮箱 zhangsan@example.com"
        cipher = security.encrypt_text(plain)
        self.assertNotIn("张三", cipher)
        self.assertNotIn("13800000000", cipher)
        self.assertTrue(cipher.startswith(security.CIPHER_PREFIX))
        self.assertEqual(security.decrypt_text(cipher), plain)

    def test_legacy_plaintext_still_readable(self):
        """历史明文数据必须能平滑读取，否则迁移即数据丢失。"""
        legacy = "未加密的旧简历内容"
        self.assertEqual(security.decrypt_text(legacy), legacy)

    def test_wrong_key_raises_instead_of_returning_cipher(self):
        cipher = security.encrypt_text("敏感内容")
        settings.DATA_ENCRYPTION_KEY = Fernet.generate_key().decode("ascii")
        with self.assertRaises(security.SecurityError):
            security.decrypt_text(cipher)

    def test_encrypt_is_idempotent_on_ciphertext(self):
        """迁移脚本与正常写入混用时不能二次加密。"""
        cipher = security.encrypt_text("内容")
        self.assertEqual(security.encrypt_text(cipher), cipher)

    def test_missing_key_raises(self):
        settings.DATA_ENCRYPTION_KEY = ""
        with self.assertRaises(security.SecurityError):
            security.encrypt_text("x")


class TestOpenidHash(unittest.TestCase):
    def setUp(self):
        self._old = settings.OPENID_PEPPER
        settings.OPENID_PEPPER = "pepper-" + "z" * 40

    def tearDown(self):
        settings.OPENID_PEPPER = self._old

    def test_hash_is_stable_and_irreversible(self):
        openid = "oAbCdEfGhIjKlMnOp"
        digest = security.hash_openid(openid)
        self.assertEqual(digest, security.hash_openid(openid))
        self.assertNotIn(openid, digest)
        self.assertEqual(len(digest), 64)

    def test_different_openid_differ(self):
        self.assertNotEqual(
            security.hash_openid("openid_a"), security.hash_openid("openid_b")
        )

    def test_different_pepper_changes_hash(self):
        first = security.hash_openid("same_openid")
        settings.OPENID_PEPPER = "another-pepper-" + "w" * 40
        self.assertNotEqual(first, security.hash_openid("same_openid"))


class TestProductionValidation(unittest.TestCase):
    def setUp(self):
        self._saved = {
            k: getattr(settings, k)
            for k in ("DEV_MODE", "JWT_SECRET", "OPENID_PEPPER", "DATA_ENCRYPTION_KEY",
                      "WX_APPID", "WX_SECRET", "CORS_ORIGINS", "PUBLIC_BASE_URL")
        }

    def tearDown(self):
        for k, v in self._saved.items():
            setattr(settings, k, v)

    def _configure_prod(self):
        settings.DEV_MODE = False
        settings.JWT_SECRET = "prod-secret-" + "a" * 40
        settings.OPENID_PEPPER = "prod-pepper-" + "b" * 40
        settings.DATA_ENCRYPTION_KEY = Fernet.generate_key().decode("ascii")
        settings.WX_APPID = "wx123"
        settings.WX_SECRET = "secret"
        settings.CORS_ORIGINS = "https://your-domain.com"
        settings.PUBLIC_BASE_URL = "https://your-domain.com"

    def test_valid_prod_config_passes(self):
        self._configure_prod()
        warnings = security.validate_production_config()
        self.assertIsInstance(warnings, list)

    def test_missing_jwt_secret_blocks_startup(self):
        self._configure_prod()
        settings.JWT_SECRET = ""
        with self.assertRaises(security.SecurityError):
            security.validate_production_config()

    def test_missing_encryption_key_blocks_startup(self):
        self._configure_prod()
        settings.DATA_ENCRYPTION_KEY = ""
        with self.assertRaises(security.SecurityError):
            security.validate_production_config()

    def test_missing_wx_config_blocks_startup(self):
        self._configure_prod()
        settings.WX_SECRET = ""
        with self.assertRaises(security.SecurityError):
            security.validate_production_config()

    def test_wildcard_cors_blocks_startup(self):
        self._configure_prod()
        settings.CORS_ORIGINS = "*"
        with self.assertRaises(security.SecurityError):
            security.validate_production_config()

    def test_http_public_url_blocks_startup(self):
        self._configure_prod()
        settings.PUBLIC_BASE_URL = "http://your-domain.com"
        with self.assertRaises(security.SecurityError):
            security.validate_production_config()

    def test_dev_mode_skips_checks_but_warns(self):
        settings.DEV_MODE = True
        settings.JWT_SECRET = ""
        warnings = security.validate_production_config()
        self.assertTrue(any("DEV_MODE" in w for w in warnings))


class TestKeyGeneration(unittest.TestCase):
    def test_generated_keys_are_usable(self):
        keys = security.generate_keys()
        self.assertGreaterEqual(len(keys["JWT_SECRET"]), 32)
        self.assertGreaterEqual(len(keys["OPENID_PEPPER"]), 32)
        # Fernet 密钥必须真的能用
        Fernet(keys["DATA_ENCRYPTION_KEY"].encode("ascii"))


if __name__ == "__main__":
    unittest.main()
