"""保留期周期清理测试：长驻服务必须反复清理，不能只在启动时清一次。"""
import os
import unittest

os.environ.setdefault("AGENT_MOCK", "true")

import asyncio
from unittest.mock import patch

from app.services import retention


class FakeSession:
    def close(self):
        pass


class TestRetentionLoop(unittest.TestCase):
    def test_loop_runs_repeatedly_and_stops_on_event(self):
        calls = []
        stop = asyncio.Event()

        async def scenario():
            def fake_purge(db):
                calls.append(1)
                if len(calls) >= 3:
                    stop.set()

            # 0.0005 分钟 = 0.03 秒，测试里不等真实的一小时
            with patch.object(retention, "purge_expired", fake_purge), \
                 patch("app.database.SessionLocal", FakeSession):
                await retention.retention_loop(interval_minutes=0.0005, stop_event=stop)

        asyncio.run(scenario())
        self.assertGreaterEqual(len(calls), 3)

    def test_nonpositive_interval_disables_loop(self):
        async def scenario():
            with patch.object(retention, "purge_expired") as fake_purge:
                await retention.retention_loop(interval_minutes=0)

        asyncio.run(scenario())  # 立即返回，不挂起
        self.assertTrue(True)  # 能走到这里即证明未阻塞


if __name__ == "__main__":
    unittest.main()
