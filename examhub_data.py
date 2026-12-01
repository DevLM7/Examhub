"""Additive migrations for existing ExamHub installations."""

FIELDS = {
    'change_requests': {'recipient_id': 'INTEGER REFERENCES users(id)'},
    'users': {'updated_at': 'TEXT', 'last_login': 'TEXT'},
    'courses': {'created_at': 'TEXT', 'updated_at': 'TEXT'},
    'exams': {'description': "TEXT NOT NULL DEFAULT ''", 'exam_start': 'TEXT', 'exam_end': 'TEXT',
              'published_at': 'TEXT', 'created_at': 'TEXT', 'updated_at': 'TEXT'},
    'assignments': {'assigned_at': 'TEXT', 'status': "TEXT NOT NULL DEFAULT 'Active'"},
    'rubrics': {'display_order': 'INTEGER NOT NULL DEFAULT 0'},
    'slots': {'created_at': 'TEXT', 'updated_at': 'TEXT'},
    'bookings': {'cancelled_at': 'TEXT', 'cancellation_reason': 'TEXT'},
    'evaluations': {'status': "TEXT NOT NULL DEFAULT 'Final'"},
    'notifications': {'type': "TEXT NOT NULL DEFAULT 'Activity'", 'title': 'TEXT', 'entity_id': 'INTEGER'},
    'audit': {'entity_type': 'TEXT', 'entity_id': 'INTEGER', 'previous_values': 'TEXT', 'updated_values': 'TEXT', 'reason': 'TEXT'},
    'jobs': {'completed_at': 'TEXT'},
}


def migrate(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        for table, fields in FIELDS.items():
            existing = {r['name'] for r in db.execute(f'PRAGMA table_info({table})')}
            for name, definition in fields.items():
                if name not in existing:
                    db.execute(f'ALTER TABLE {table} ADD COLUMN {name} {definition}')
        db.execute("INSERT OR IGNORE INTO student_profiles(user_id) SELECT id FROM users WHERE role='student'")
        db.execute("INSERT OR IGNORE INTO examiner_profiles(user_id) SELECT id FROM users WHERE role='examiner'")
        # Historical final marks and the rubric snapshots used to produce them are preserved.
        db.execute('''UPDATE rubrics SET max_marks=ROUND(weight * (SELECT max_marks FROM exams WHERE id=exam_id)/100, 4)
                      WHERE exam_id NOT IN (SELECT b.exam_id FROM bookings b JOIN evaluations ev ON ev.booking_id=b.id)
                        AND exam_id IN (SELECT r.exam_id FROM rubrics r JOIN exams e ON e.id=r.exam_id GROUP BY r.exam_id HAVING ABS(SUM(r.weight)-100)<0.01 AND ABS(SUM(r.max_marks)-MAX(e.max_marks))>0.01)''')
        for table in ('users','courses','exams','slots','assignments'):
            created = 'assigned_at' if table=='assignments' else 'created_at'
            db.execute(f"UPDATE {table} SET {created}=COALESCE({created},CURRENT_TIMESTAMP) WHERE {created} IS NULL")
            db.execute(f'''CREATE TRIGGER IF NOT EXISTS {table}_created AFTER INSERT ON {table}
                WHEN NEW.{created} IS NULL BEGIN UPDATE {table} SET {created}=CURRENT_TIMESTAMP WHERE rowid=NEW.rowid; END''')
            if table != 'assignments':
                db.execute(f'''CREATE TRIGGER IF NOT EXISTS {table}_updated AFTER UPDATE ON {table}
                    WHEN NEW.updated_at IS OLD.updated_at BEGIN UPDATE {table} SET updated_at=CURRENT_TIMESTAMP WHERE rowid=NEW.rowid; END''')
        db.commit()
    except Exception:
        db.rollback()
        raise
