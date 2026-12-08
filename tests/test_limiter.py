"""每日额度测试：并发预留不能超额，失败必须退还。

这是并发竞态的回归防线——旧实现「先 count_today 再落库」在并发下会放行
超过 DAILY_FREE_LIMIT 的请求。
"""
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor

os.environ.setdefault("AGENT_MOCK", "true")
os.environ.setdefault("DATA_ENCRYPTION_KEY", "")
os.environ.setdefault("JWT_SECRET", "test-secret-" + "x" * 40)
os.environ.setdefault("OPENID_PEPPER", "test-pepper-" + "x" * 40)

from cryptography.fernet import Fernet
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.database import Base
from app.models import Generation, User
from app.services import limiter


class TestDailyQuota(unittest.TestCase):
    def setUp(self):
        self._old_limit = settings.DAILY_FREE_LIMIT
        self._old_key = settings.DATA_ENCRYPTION_KEY
        settings.DAILY_FREE_LIMIT = 3
        settings.DATA_ENCRYPTION_KEY = Fernet.generate_key().decode("ascii")

        self._tmp = tempfile.TemporaryDirectory()
        self.engine = create_engine(
            f"sqlite:///{os.path.join(self._tmp.name, 'quota.db')}",
            connect_args={"check_same_thread": False},
        )
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine)

        db = self.Session()
        db.add(User(openid_hash="test-user"))
        db.commit()
        db.close()

    def tearDown(self):
        settings.DAILY_FREE_LIMIT = self._old_limit
        settings.DATA_ENCRYPTION_KEY = self._old_key
        self.engine.dispose()
        self._tmp.cleanup()

    def test_reserve_is_atomic_under_concurrency(self):
        """10 个并发请求争抢 3 次额度，只能成功 3 次。"""
        def reserve(_):
            db = self.Session()
            try:
                return limiter.reserve_quota(db, 1)
            except limiter.QuotaExceeded:
                return None
            finally:
                db.close()

        with ThreadPoolExecutor(max_workers=10) as pool:
            results = list(pool.map(reserve, range(10)))

        self.assertEqual(sum(r is not None for r in results), 3)
        db = self.Session()
        self.assertEqual(limiter.remaining_today(db, 1), 0)
        self.assertEqual(db.query(limiter.DailyQuota).count(), 1)
        db.close()

    def test_failed_generation_releases_quota(self):
        """失败不消耗次数：预留 2 次、退 1 次，还能再预留 2 次。"""
        db = self.Session()
        limiter.reserve_quota(db, 1)
        limiter.reserve_quota(db, 1)
        self.assertEqual(limiter.remaining_today(db, 1), 1)
        limiter.release_quota(db, 1)
        self.assertEqual(limiter.remaining_today(db, 1), 2)
        limiter.reserve_quota(db, 1)
        limiter.reserve_quota(db, 1)
        self.assertEqual(limiter.remaining_today(db, 1), 0)
        with self.assertRaises(limiter.QuotaExceeded):
            limiter.reserve_quota(db, 1)
        db.close()

    def test_existing_generations_are_counted(self):
        """旧数据（引入配额表前已生成的记录）首次预留时并入计数。"""
        db = self.Session()
        for _ in range(2):
            db.add(Generation(user_id=1, jd_text="jd", resume_text="resume"))
        db.commit()
        self.assertEqual(limiter.count_today(db, 1), 2)

        limiter.reserve_quota(db, 1)
        self.assertEqual(limiter.remaining_today(db, 1), 0)
        with self.assertRaises(limiter.QuotaExceeded):
            limiter.reserve_quota(db, 1)
        db.close()

    def test_quota_is_per_day(self):
        """跨天重置：昨天的额度不影响今天。"""
        from datetime import date, timedelta

        db = self.Session()
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        db.execute(
            limiter.text(
                "INSERT INTO daily_quota (user_id, day, used) VALUES (:u, :d, 3)"
            ),
            {"u": 1, "d": yesterday},
        )
        db.commit()
        self.assertEqual(limiter.remaining_today(db, 1), 3)
        limiter.reserve_quota(db, 1)
        self.assertEqual(limiter.remaining_today(db, 1), 2)
        db.close()


if __name__ == "__main__":
    unittest.main()
