"""登录接口回归：code 必须能从 JSON body 读取。

线上事故：后端原来只从 URL query 读 code，而小程序 wx.request 把 code
放在 JSON body 里，导致生产环境 /auth/login 全部 400、后续接口全部 401。
本地 DEV_MODE 不校验 code 所以长期未暴露。本测试锁定该边界。
"""
import os

os.environ.setdefault("AGENT_MOCK", "true")

import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.config import settings
from app.main import app

HTTPS_HEADERS = {"X-Forwarded-Proto": "https"}


class TestLoginCodeSources(unittest.TestCase):
    def setUp(self):
        # 生产模式中间件强制 HTTPS；用 https base_url 让 request.url.scheme 为 https
        self.client = TestClient(app, base_url="https://testserver")
        self._old_dev = settings.DEV_MODE

    def tearDown(self):
        settings.DEV_MODE = self._old_dev

    def test_code_from_json_body(self):
        """小程序实际用法：code 在 JSON body，DEV_MODE=false 也必须成功。"""
        settings.DEV_MODE = False
        with patch("app.routers.auth._exchange_code_for_openid", return_value="openid-json") as mock:
            resp = self.client.post(
                "/auth/login",
                json={"code": "code-from-json"},
                headers=HTTPS_HEADERS,
            )
        self.assertEqual(resp.status_code, 200, resp.text)
        self.assertIn("token", resp.json())
        mock.assert_awaited_once_with("code-from-json")

    def test_code_from_query_param(self):
        """兼容旧调用方式：code 在 URL query。"""
        settings.DEV_MODE = False
        with patch("app.routers.auth._exchange_code_for_openid", return_value="openid-query") as mock:
            resp = self.client.post("/auth/login?code=code-from-query", headers=HTTPS_HEADERS)
        self.assertEqual(resp.status_code, 200, resp.text)
        mock.assert_awaited_once_with("code-from-query")

    def test_code_from_form_body(self):
        """兼容表单提交。"""
        settings.DEV_MODE = False
        with patch("app.routers.auth._exchange_code_for_openid", return_value="openid-form") as mock:
            resp = self.client.post(
                "/auth/login",
                content="code=code-from-form",
                headers={**HTTPS_HEADERS, "Content-Type": "application/x-www-form-urlencoded"},
            )
        self.assertEqual(resp.status_code, 200, resp.text)
        mock.assert_awaited_once_with("code-from-form")

    def test_missing_code_still_400(self):
        """两个位置都没有 code 时，仍应明确返回 400。"""
        settings.DEV_MODE = False
        resp = self.client.post("/auth/login", json={}, headers=HTTPS_HEADERS)
        self.assertEqual(resp.status_code, 400, resp.text)
        self.assertIn("缺少 code", resp.text)

    def test_dev_mode_ignores_code(self):
        """开发模式无需 code，直接放行。"""
        settings.DEV_MODE = True
        resp = self.client.post("/auth/login")
        self.assertEqual(resp.status_code, 200, resp.text)
        self.assertIn("token", resp.json())


if __name__ == "__main__":
    unittest.main()
