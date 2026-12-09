"""公安联网备案悬挂回归。

合规要求：网站首页底部必须展示备案图标 + 备案号，且备案号可点击跳转到
全国互联网安全管理服务平台的查询页。图标用 base64 内嵌，避免部署时漏传
静态文件导致备案号裸奔。本测试锁定这几个要件。
"""
import base64
import os

os.environ.setdefault("AGENT_MOCK", "true")

import unittest

from fastapi.testclient import TestClient

from app.main import app, BEIAN_ICON_B64, BEIAN_NUMBER, BEIAN_URL, ICP_NUMBER, ICP_URL


class TestBeianDisplay(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_root_returns_html_with_beian(self):
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("text/html", resp.headers["content-type"])
        html = resp.text
        self.assertIn(BEIAN_NUMBER, html)
        self.assertIn(BEIAN_URL, html)
        self.assertIn(ICP_NUMBER, html)
        self.assertIn(ICP_URL, html)
        self.assertIn('rel="noreferrer"', html)
        self.assertIn('target="_blank"', html)
        self.assertNotIn("__ICP_", html)
        self.assertNotIn("__BEIAN_", html)

    def test_icon_is_embedded_png(self):
        raw = base64.b64decode(BEIAN_ICON_B64)
        self.assertEqual(raw[:8], b"\x89PNG\r\n\x1a\n")
        self.assertIn("data:image/png;base64,", self.client.get("/").text)

    def test_health_json_still_available(self):
        """首页改版不影响健康检查：/health 仍返回 JSON。"""
        resp = self.client.get("/health")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["status"], "ok")


if __name__ == "__main__":
    unittest.main()
