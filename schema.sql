PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS users (
 id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE COLLATE NOCASE,
 password TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('admin','examiner','student')),
 department TEXT NOT NULL DEFAULT '', contact TEXT NOT NULL DEFAULT '', active INTEGER NOT NULL DEFAULT 1,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS one_admin ON users(role) WHERE role='admin';
CREATE TABLE IF NOT EXISTS courses (
 id INTEGER PRIMARY KEY, code TEXT UNIQUE NOT NULL, name TEXT NOT NULL,
 description TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'Active' CHECK(status IN ('Active','Inactive'))
);
CREATE TABLE IF NOT EXISTS exams (
 id INTEGER PRIMARY KEY, course_id INTEGER NOT NULL REFERENCES courses(id), name TEXT NOT NULL,
 type TEXT NOT NULL CHECK(type IN ('Viva','Practical','Project Demo','Assessment')),
 duration INTEGER NOT NULL CHECK(duration>0), max_marks REAL NOT NULL CHECK(max_marks>0),
 slot_start TEXT NOT NULL, slot_end TEXT NOT NULL, booking_start TEXT NOT NULL, booking_end TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT 'Draft' CHECK(status IN ('Draft','Slot Creation','Booking Open','Closed','Completed')),
 published INTEGER NOT NULL DEFAULT 0, instructions TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS assignments (
 exam_id INTEGER NOT NULL REFERENCES exams(id) ON DELETE CASCADE,
 examiner_id INTEGER NOT NULL REFERENCES users(id), PRIMARY KEY(exam_id,examiner_id)
);
CREATE TABLE IF NOT EXISTS rubrics (
 id INTEGER PRIMARY KEY, exam_id INTEGER NOT NULL REFERENCES exams(id) ON DELETE CASCADE,
 name TEXT NOT NULL, max_marks REAL NOT NULL CHECK(max_marks>0),
 weight REAL NOT NULL CHECK(weight>0 AND weight<=100), description TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS slots (
 id INTEGER PRIMARY KEY, exam_id INTEGER NOT NULL REFERENCES exams(id), examiner_id INTEGER NOT NULL REFERENCES users(id),
 starts_at TEXT NOT NULL, ends_at TEXT NOT NULL, capacity INTEGER NOT NULL CHECK(capacity>0),
 status TEXT NOT NULL DEFAULT 'Available' CHECK(status IN ('Available','Full','Cancelled','Completed')),
 meeting_link TEXT NOT NULL DEFAULT '', location TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS bookings (
 id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES users(id), slot_id INTEGER NOT NULL REFERENCES slots(id),
 exam_id INTEGER NOT NULL REFERENCES exams(id), created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 status TEXT NOT NULL DEFAULT 'Booked' CHECK(status IN ('Booked','Cancelled','Completed'))
);
CREATE UNIQUE INDEX IF NOT EXISTS one_live_booking ON bookings(student_id,exam_id) WHERE status!='Cancelled';
CREATE INDEX IF NOT EXISTS bookings_slot ON bookings(slot_id,status);
CREATE INDEX IF NOT EXISTS slots_exam ON slots(exam_id,starts_at);
CREATE TABLE IF NOT EXISTS evaluations (
 id INTEGER PRIMARY KEY, booking_id INTEGER NOT NULL UNIQUE REFERENCES bookings(id),
 examiner_id INTEGER NOT NULL REFERENCES users(id), total REAL NOT NULL,
 remarks TEXT NOT NULL DEFAULT '', scores TEXT NOT NULL, evaluated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS audit (
 id INTEGER PRIMARY KEY, actor_id INTEGER REFERENCES users(id), action TEXT NOT NULL,
 detail TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS jobs (
 id TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), status TEXT NOT NULL,
 filename TEXT, error TEXT, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS notifications (
 id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), message TEXT NOT NULL,
 read INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS student_profiles (
 user_id INTEGER PRIMARY KEY REFERENCES users(id), enrollment TEXT UNIQUE, academic_year TEXT NOT NULL DEFAULT '',
 program TEXT NOT NULL DEFAULT '', additional_info TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS examiner_profiles (
 user_id INTEGER PRIMARY KEY REFERENCES users(id), employee_id TEXT UNIQUE
);
CREATE TABLE IF NOT EXISTS evaluation_scores (
 evaluation_id INTEGER NOT NULL REFERENCES evaluations(id) ON DELETE CASCADE,
 rubric_id INTEGER NOT NULL REFERENCES rubrics(id), marks REAL NOT NULL CHECK(marks>=0),
 remarks TEXT NOT NULL DEFAULT '', PRIMARY KEY(evaluation_id,rubric_id)
);
CREATE TABLE IF NOT EXISTS monthly_reports (
 period TEXT PRIMARY KEY, content TEXT NOT NULL, generated_at TEXT NOT NULL,
 delivery_status TEXT NOT NULL DEFAULT 'Pending'
);
CREATE TABLE IF NOT EXISTS delivery_logs (
 delivery_key TEXT PRIMARY KEY, kind TEXT NOT NULL, recipient TEXT NOT NULL,
 subject TEXT NOT NULL, body TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'Pending',
 attempts INTEGER NOT NULL DEFAULT 0, updated_at TEXT NOT NULL, error TEXT
);
CREATE TABLE IF NOT EXISTS revoked_tokens (
 token_id TEXT PRIMARY KEY, expires_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS change_requests (
 id INTEGER PRIMARY KEY,
 booking_id INTEGER REFERENCES bookings(id), slot_id INTEGER REFERENCES slots(id),
 requester_id INTEGER NOT NULL REFERENCES users(id),
 subject TEXT NOT NULL CHECK(length(subject) BETWEEN 1 AND 120),
 status TEXT NOT NULL DEFAULT 'Open' CHECK(status IN ('Open','Approved','Declined')),
 created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
 CHECK((booking_id IS NULL) != (slot_id IS NULL))
);
CREATE INDEX IF NOT EXISTS change_requests_booking ON change_requests(booking_id);
CREATE INDEX IF NOT EXISTS change_requests_slot ON change_requests(slot_id);
CREATE TABLE IF NOT EXISTS change_request_messages (
 id INTEGER PRIMARY KEY, request_id INTEGER NOT NULL REFERENCES change_requests(id),
 author_id INTEGER NOT NULL REFERENCES users(id),
 body TEXT NOT NULL CHECK(length(body) BETWEEN 1 AND 2000), created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS change_request_messages_thread ON change_request_messages(request_id,id);
