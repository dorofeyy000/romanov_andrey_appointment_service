from sqlalchemy import text

from app.database import Base, engine
from app.models import active_appointment_index, slot_filtered_schedule_index, slot_schedule_index

with engine.begin() as conn:
    Base.metadata.create_all(bind=conn)
    slot_schedule_index.create(conn, checkfirst=True)
    slot_filtered_schedule_index.create(conn, checkfirst=True)
    active_appointment_index.create(conn, checkfirst=True)

    if conn.dialect.name == "postgresql":
        conn.execute(text("""
            ALTER TABLE appointments DROP CONSTRAINT IF EXISTS appointments_slot_id_key;

            CREATE TABLE IF NOT EXISTS schedule_cache_revision (
                id integer PRIMARY KEY CHECK (id = 1),
                version uuid NOT NULL
            );
            INSERT INTO schedule_cache_revision (id, version)
            VALUES (1, gen_random_uuid()) ON CONFLICT (id) DO NOTHING;

            CREATE OR REPLACE FUNCTION bump_schedule_cache_revision()
            RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                UPDATE schedule_cache_revision SET version = gen_random_uuid() WHERE id = 1;
                RETURN NULL;
            END;
            $$;

            CREATE OR REPLACE TRIGGER slots_schedule_cache_revision
            AFTER INSERT OR UPDATE OR DELETE OR TRUNCATE ON slots
            FOR EACH STATEMENT EXECUTE FUNCTION bump_schedule_cache_revision();
        """))
print("Database schema created")
