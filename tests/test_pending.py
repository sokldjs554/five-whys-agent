import os
from unittest.mock import Mock, call
from uuid import uuid4

import pytest

redis = pytest.importorskip("redis")
from redis.backoff import NoBackoff
from redis.retry import Retry

from fivewhys.desk.pending import enqueue_pending


def test_retry_stops_after_two_attempts():
    client = Mock(spec=redis.Redis)
    first_error = redis.TimeoutError("first reply timed out")
    final_error = redis.TimeoutError("second reply timed out")
    client.zadd.side_effect = [first_error, final_error]

    with pytest.raises(redis.TimeoutError) as exc:
        enqueue_pending(client, "pending", "job-1", 10)

    assert exc.value is final_error
    assert client.zadd.call_args_list == [
        call("pending", {"job-1": 10}, nx=True),
        call("pending", {"job-1": 10}, nx=True),
    ]


def test_connection_error_retries_once_then_succeeds():
    client = Mock(spec=redis.Redis)
    client.zadd.side_effect = [redis.ConnectionError("connection lost"), 1]

    assert enqueue_pending(client, "pending", "job-1", 10) == 1
    assert client.zadd.call_count == 2


def test_non_retryable_error_is_not_retried():
    client = Mock(spec=redis.Redis)
    error = redis.ResponseError("WRONGTYPE")
    client.zadd.side_effect = error

    with pytest.raises(redis.ResponseError) as exc:
        enqueue_pending(client, "pending", "job-1", 10)

    assert exc.value is error
    client.zadd.assert_called_once_with("pending", {"job-1": 10}, nx=True)


def test_lost_reply_does_not_duplicate_pending_job():
    socket_path = os.environ.get("PRACTICE_REDIS_SOCKET")
    if not socket_path:
        pytest.skip("requires PRACTICE_REDIS_SOCKET for disposable local Redis")

    client = redis.Redis(
        unix_socket_path=socket_path,
        socket_connect_timeout=1,
        socket_timeout=1,
        retry=Retry(NoBackoff(), 0),
    )
    key = f"fivewhys:practice:pending:{uuid4().hex}"
    unreliable = Mock(spec=redis.Redis)
    attempts = 0

    def write_then_lose_first_reply(*args, **kwargs):
        nonlocal attempts
        attempts += 1
        result = client.zadd(*args, **kwargs)
        if attempts == 1:
            raise redis.TimeoutError("reply lost after successful write")
        return result

    unreliable.zadd.side_effect = write_then_lose_first_reply
    try:
        assert enqueue_pending(unreliable, key, "job-1", 10) == 0
        assert unreliable.zadd.call_count == 2
        assert enqueue_pending(client, key, "job-1", 20) == 0
        assert client.zcard(key) == 1
        assert client.zscore(key, "job-1") == 10
    finally:
        try:
            client.delete(key)
        finally:
            client.close()
