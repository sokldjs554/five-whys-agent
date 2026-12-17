import os
from unittest.mock import Mock
from uuid import uuid4

import pytest

redis = pytest.importorskip("redis")
from fivewhys.desk.pending import enqueue_pending


def test_retry_stops_after_two_attempts():
    # TODO[3B] Mock으로 타임아웃을 연속 발생시키고 최종 예외와 zadd 호출 횟수를 확인하세요.
    pytest.skip("실습 3B 미작성")


def test_lost_reply_does_not_duplicate_pending_job():
    # TODO[3C] 전용 로컬 소켓에서 첫 저장 직후 응답 유실을 재현하세요. 고유 키를 만들고 finally에서 정리하세요.
    pytest.skip("실습 3C 미작성")
