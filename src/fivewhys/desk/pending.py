"""독립 실습 모듈. 운영 워커에 연결되지 않습니다."""
from redis.exceptions import ConnectionError, TimeoutError


def enqueue_pending(client, key, job_id, score):
    # TODO[3A] 동일 대기 작업의 순위를 유지하세요. 연결 오류와 시간 초과만 한 번 더 시도하고 최종 예외를 전달하세요.
    raise NotImplementedError("실습 3A 미작성")
