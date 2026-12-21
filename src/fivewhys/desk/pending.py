"""독립 실습 모듈. 운영 워커에 연결되지 않습니다."""
from redis.exceptions import ConnectionError, TimeoutError


def enqueue_pending(client, key, job_id, score):
    """Keep a pending job's first score, retrying one uncertain write.

    A zero result can mean the first write succeeded but its reply was lost.
    This protects membership only while the job remains in the pending set.
    """
    try:
        return client.zadd(key, {job_id: score}, nx=True)
    except (ConnectionError, TimeoutError):
        return client.zadd(key, {job_id: score}, nx=True)
