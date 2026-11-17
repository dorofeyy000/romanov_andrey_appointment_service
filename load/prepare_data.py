from __future__ import annotations

import json
import sys
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
load_dotenv(PROJECT_ROOT / ".env", override=True)

from app.database import SessionLocal  # noqa: E402
from app.models import Appointment, Slot  # noqa: E402

SLOT_POOL_SIZE = 50_000
APPOINTMENT_POOL_SIZE = 20_000


def main() -> None:
    output_path = Path(__file__).with_name("fixtures.json")

    with SessionLocal() as db:
        available_slots = (
            db.query(Slot.id, Slot.specialist_id, Slot.service_id)
            .outerjoin(Appointment, Appointment.slot_id == Slot.id)
            .filter(Slot.is_available.is_(True), Appointment.id.is_(None))
            .order_by(Slot.id)
            .limit(SLOT_POOL_SIZE)
            .all()
        )

        booked_appointments = (
            db.query(Appointment.id)
            .filter(Appointment.status == "booked")
            .order_by(Appointment.id)
            .limit(APPOINTMENT_POOL_SIZE)
            .all()
        )

    slots = [
        {
            "id": int(row.id),
            "specialist_id": int(row.specialist_id),
            "service_id": int(row.service_id),
        }
        for row in available_slots
    ]
    appointment_ids = [int(row.id) for row in booked_appointments]

    if len(slots) < 1_000:
        raise SystemExit(
            f"Недостаточно свободных слотов без записи: {len(slots)}. "
            "Сначала восстановите рабочее наполнение."
        )
    if len(appointment_ids) < 1_000:
        raise SystemExit(
            f"Недостаточно активных записей для теста отмены: {len(appointment_ids)}. "
            "Сначала восстановите рабочее наполнение."
        )

    payload = {
        "slots": slots,
        "appointment_ids": appointment_ids,
    }
    output_path.write_text(
        json.dumps(payload, ensure_ascii=False),
        encoding="utf-8",
    )
    (Path(__file__).parent / "results").mkdir(exist_ok=True)

    print(f"Подготовлен файл: {output_path}")
    print(f"Свободные слоты без существующих записей: {len(slots)}")
    print(f"Активные записи для просмотра и отмены: {len(appointment_ids)}")
    print("Данные только прочитаны из PostgreSQL; база не изменялась.")


if __name__ == "__main__":
    main()
