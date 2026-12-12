import logging
from datetime import date
from uuid import UUID

from pydantic import TypeAdapter, ValidationError
from redis import Redis
from redis.backoff import NoBackoff
from redis.exceptions import RedisError
from redis.retry import Retry

from app.config import REDIS_URL, SCHEDULE_CACHE_PREFIX
from app.schemas import SlotOut


logger = logging.getLogger(__name__)
slot_list = TypeAdapter(list[SlotOut])
schedule_cache = (
    Redis.from_url(
        REDIS_URL,
        socket_connect_timeout=0.15,
        socket_timeout=0.15,
        retry=Retry(NoBackoff(), 0),
    )
    if REDIS_URL else None
)


def schedule_cache_key(
    specialist_id: int | None,
    service_id: int | None,
    from_date: date | None,
    to_date: date | None,
    available: bool,
    limit: int,
    revision: UUID,
) -> str:
    filters = (specialist_id, service_id, from_date, to_date, int(available), limit, revision)
    suffix = ":".join("*" if value is None else str(value) for value in filters)
    return f"{SCHEDULE_CACHE_PREFIX}:slots:v1:{suffix}"


def load_cached_slots(key: str) -> list[SlotOut] | None:
    try:
        value = schedule_cache.get(key)
        return slot_list.validate_json(value) if value is not None else None
    except (RedisError, ValidationError) as exc:
        logger.debug("Schedule cache read failed: %s", exc)
        return None


def store_cached_slots(key: str, slots: list[SlotOut]) -> None:
    try:
        schedule_cache.set(key, slot_list.dump_json(slots), ex=90)
    except RedisError as exc:
        logger.debug("Schedule cache write failed: %s", exc)
