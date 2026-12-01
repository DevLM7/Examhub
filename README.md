# ExamHub — Examination Management Portal V2

A complete local application using **Flask APIs, Vue 3, Bootstrap 5, SQLite, Redis and Celery**. Vue, Chart.js and Bootstrap are included in `static/vendor`; the UI needs no CDN or Node build step. Jinja is not used for the UI. SQLite tables and the single administrator are created by code.

## Start on Windows

Install Python 3.11+ first. Open PowerShell inside this project directory:

```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1
```

Double-click **Start ExamHub.cmd** for the same startup. It uses an existing Python installation with the required packages or creates a project-local virtual environment and installs them. It then initializes the database, seeds example data if the database is empty, and starts the application. Visit **http://127.0.0.1:5000**. First-time dependency installation needs internet; subsequent starts use the bundled assets and installed dependencies.

Alternatively, run each step yourself:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m flask --app app init-db
.\.venv\Scripts\python.exe -m flask --app app seed-demo
.\.venv\Scripts\python.exe app.py
```

On Linux/macOS, use `python3 -m venv .venv`, activate `.venv/bin/activate`, then `pip install -r requirements.txt`, `flask --app app seed-demo`, and `python app.py`.

## Demo accounts

| Role | Email | Password |
|---|---|---|
| Admin | admin@emp.local | Admin@12345 |
| Examiner | examiner@emp.local | Examiner@123 |
| Examiner | arjun@emp.local | Examiner@123 |
| Student | student@emp.local | Student@123 |
| Student | ananya@emp.local | Student@123 |

The login page's demo buttons fill these credentials. Students can self-register. Examiner accounts can only be created by the administrator. These are fictional local demo accounts.

The seed includes eight courses and nine examinations at different stages, assigned examiners, proportional rubric weights, future slots, an active booking, and a published scorecard. Demo dates are relative to the date of initial seeding. Seeding is deliberately idempotent and does not overwrite an existing institution. For a new demo later, set `EMP_INSTANCE` to a new empty folder before seeding; this also preserves the earlier history.

## Redis, worker and scheduled jobs

The website can serve database-backed screens when Redis is offline; it skips caching. **Background exports require Redis and a running worker. Scheduled jobs also require one running scheduler.** They are real Celery jobs, not simulated success messages.

Start Redis using an existing local Redis installation (`redis-server`) or Docker Desktop:

```powershell
docker compose up -d redis
```

Then open two more PowerShell terminals in the project:

```powershell
# Terminal 2
powershell -ExecutionPolicy Bypass -File .\start-worker.ps1

# Terminal 3
powershell -ExecutionPolicy Bypass -File .\start-scheduler.ps1
```

Or use `python -m celery -A tasks.celery worker --pool=solo --loglevel=info` and `python -m celery -A tasks.celery beat --loglevel=info --schedule instance/celerybeat-schedule` in your activated virtual environment. The solo pool supports local Windows demonstration; Linux is the preferred Celery deployment platform. Start only one beat scheduler. Redis is an external service and is not included as a Windows executable.

| Task | Trigger | Result |
|---|---|---|
| `emp.daily_reminders` | Every day, 08:00 institution time | Email + in-app notification for bookings in the next 24 hours, with name, time, examiner and instructions |
| `emp.monthly_report` | First day of each month, 07:00 | Prior calendar month's conducted exams, students evaluated, completed bookings, pending evaluations and examiner workload, as HTML email |
| `emp.export_history` | Student History → Export history as CSV | Async CSV with required columns, progress states, completion notification and authorized download |

For an immediate demonstration, enqueue scheduled jobs manually:

```powershell
.\.venv\Scripts\python.exe -m celery -A tasks.celery call emp.daily_reminders
.\.venv\Scripts\python.exe -m celery -A tasks.celery call emp.monthly_report
```

Emails default to a **local outbox**: open the generated `.eml` files in `instance/outbox`. This allows demos without a mail provider. To send real email, configure SMTP environment variables consistently in the worker terminal. No real email was sent during project creation.

```powershell
$env:SMTP_HOST = 'smtp.your-provider.example'
$env:SMTP_PORT = '587'
$env:SMTP_TLS = '1'
$env:SMTP_USER = 'your-username'
$env:SMTP_PASSWORD = 'your-app-password'
$env:MAIL_FROM = 'examinations@your-institution.example'
```

## Role workflows

**Admin:** create a course; create an examination and assign active examiners; configure a rubric totaling 100%; set ordered slot-creation and booking dates; select the matching status to open or close each window. Manage people, search exams/bookings, inspect slots, reschedule a slot, change its assigned examiner, or move an individual student booking to an available slot of the same exam. Publish results only after all active bookings are evaluated. Analytics show pipeline, trends, course averages and faculty workload. Account deactivation preserves records.

**Examiner:** see assigned exams and their rubrics; create availability while both the status and configured slot window are open; update or cancel unbooked slots in that window; see booked students; enter criterion scores and remarks once a slot starts; mark a fully evaluated slot complete. Completing every non-cancelled slot also completes the exam. Admin publication remains separate.

**Student:** self-register, edit profile, search/filter exams, see slots, book one slot per exam, cancel before the booking deadline, inspect upcoming bookings and complete history, view published results and feedback, print/save a scorecard as PDF through the browser, and request/download a CSV export.

Open workspaces check for changes every five seconds and when the window regains focus. The Refresh button also requests current data. Updates preserve unsaved form edits. Administrators can view and filter booked, cancelled and completed records in Bookings.

All deadlines use `EMP_TIMEZONE` (default **Asia/Kolkata**). Timestamps in SQLite are naive institution-local ISO times. This is a single-institution application; use a consistent institution timezone across the app, worker, scheduler and browser. Date windows must follow `slot_start < slot_end <= booking_start < booking_end`; sessions must start after booking closes and fit the examination period and duration. For a same-day session, schedule the slot-creation and student-booking windows earlier that day. Status is a manual admin gate in addition to these dates, so the date alone does not open a closed exam.

Capacity counts seats across all non-cancelled bookings, including completed ones. The database uses `BEGIN IMMEDIATE`, a partial unique index, foreign keys and server checks to prevent concurrent overbooking and duplicate active bookings. Examiner/student time conflicts are blocked. Historical records cannot be deleted while referenced. Admin rescheduling and reassignment notify affected students and are recorded in the audit trail; evaluated slots cannot be moved.

Criterion maxima add up to the examination maximum. Each weight equals its percentage of the maximum. The server adds awarded marks directly.

`total = sum(awarded criterion marks)`

Rubrics are locked after the first evaluation. Students receive no unpublished marks, feedback or score details through the booking API or CSV. Final evaluations are locked on submission. Examiners can save partial drafts before submitting. Score snapshots preserve criterion labels, maxima and weights for history.

## Scheduling and publication

Create a draft in **Examinations → Create examination**. The wizard collects assessment settings, ordered timelines, an examination period, examiners and a rubric. Open slot creation in the examination editor. Examiner actions also require the current time to be within that window. Students can reserve a future session while booking is open. The slot form shows the selected examination’s deadline in institution time.

The normal progression is Draft → Slot Creation → Booking Open → Closed → Completed. An administrator can close slot creation early. Closed examinations can return to booking within the valid dates. Reopening slot creation requires an examination without booking history. Completed examinations stay closed. Finishing all sessions can complete the examination automatically. Publication is a separate administrator action. Final marks and feedback stay private until publication.

On the sign-in screen choose **Admin**, **Examiner** or **Student**, then **Sign in**. The top bar has **Log out** on desktop and mobile. New sign-ins use revocable tokens.

## Booking and slot change requests

Open **Bookings → Request change**, choose the relevant booking, then use **Send to** to select the student, assigned examiner, administrator or everyone involved. The available roles depend on your profile and the linked record. For a single recipient, only the sender and that recipient can access the conversation, subject to current booking ownership and examiner assignment. Shared booking conversations include all three roles. Slot conversations concern the assigned examiner and administrator. Include the administrator when asking for a formal scheduling decision.

Participants can reply until an administrator approves or declines with a reason. Replies and decisions generate in-app notifications. Approval records the decision. To apply it, the administrator opens **Manage booking** or the slot editor from the approved conversation and saves the new schedule. Capacity, conflict and eligibility checks still apply. After reassignment, access follows the current examiner.

The authenticated API collection is `/api/change-requests`. GET lists visible requests. POST accepts a single booking_id or slot_id, a subject, a message and recipient_role (student, examiner, admin or shared). Older clients default to shared. GET on a request ID returns the conversation. POST to its messages endpoint adds a reply. Admins can POST a status of Approved or Declined and a reason in the message field to its decision endpoint.

## API reference

Send `Content-Type: application/json`. Except login/register, endpoints require `Authorization: Bearer <JWT>`. Tokens expire after eight hours. Role is read from the current database user, not trusted from the client. Errors return `{"error":"message"}` with an appropriate HTTP status.

| Methods | Resource | Access / purpose |
|---|---|---|
| POST | `/api/register` | Public; name, email, password; always creates student |
| POST | `/api/login` | Public; email/password → token and user |
| GET, PUT | `/api/me` | Own profile; optional password update |
| GET, POST | `/api/users` | Admin; list/search `?q=` or create examiner |
| PUT | `/api/users/:id` | Admin; name, department, contact, active |
| GET, POST | `/api/courses` | Authenticated list; admin create |
| PUT, DELETE | `/api/courses/:id` | Admin; edit/remove unreferenced course |
| GET, POST | `/api/exams` | Role-filtered list (`?q=&status=`); admin create |
| GET, PUT, DELETE | `/api/exams/:id` | Authorized detail; admin update/remove |
| GET, PUT | `/api/exams/:id/rubrics` | Authorized read; admin replaces `criteria` list |
| POST | `/api/exams/:id/publish` | Admin result publication |
| GET, POST | `/api/slots` | Role-filtered schedules (`?exam_id=`); examiner/admin create |
| PUT, DELETE | `/api/slots/:id` | Authorized edit/reschedule or cancel |
| POST | `/api/slots/:id/complete` | Owning examiner; all active bookings evaluated |
| GET, POST | `/api/bookings` | Role-filtered list (`?q=`); student books `slot_id` |
| POST | `/api/bookings/:id/cancel` | Owning student before deadline, or admin |
| POST | `/api/bookings/:id/move` | Admin; target `slot_id` in same examination |
| PUT | `/api/bookings/:id/evaluation` | Owning examiner; `scores` object keyed by rubric ID, remarks |
| GET | `/api/dashboard` | Role-specific counts and admin activity |
| GET | `/api/reports` | Admin; pipeline, workload, course averages and trends |
| GET | `/api/notifications` | Own latest 30 notifications |
| GET, POST | `/api/exports` | Student; own jobs or enqueue new export |
| GET | `/api/exports/:id/download` | Export owner; completed CSV |

Example examination creation body:

```json
{"course_id":1,"name":"Final viva","type":"Viva","duration":30,"max_marks":100,
 "slot_start":"2027-01-01T09:00:00","slot_end":"2027-01-03T17:00:00",
 "booking_start":"2027-01-04T09:00:00","booking_end":"2027-01-08T17:00:00",
 "status":"Draft","examiner_ids":[2],"instructions":"Bring student ID."}
```

Redis caches examination lists and detail records for 300 seconds, rubrics for 600 seconds, and schedules and institution totals for 60 seconds. Versioned keys invalidate cache after mutations. Booking authorization and capacity always query SQLite inside the write transaction, never trust cached seats.

## Tests and validation

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
node --test tests/test_frontend.cjs
```

The standard-library suite creates isolated databases and tests RBAC, registration/single-admin rules, profile validation, course history protection, booking windows, concurrent duplicate/capacity races, overlap rejection, cancellation/rebooking, slot creation, rescheduling/reassignment, direct scoring, drafts, final locks and publication privacy, report/search APIs, job queuing, CSV ownership, reminder contents and monthly report generation.

The suite runs a real Celery worker and scheduler against Celery's in-memory test transport and sends test mail to a loopback SMTP sink. Set `EMP_INTEGRATION_REDIS_URL` to the URL of a dedicated test Redis database before running the Python suite to also exercise the live Redis dispatch and connection checks. The test uses an isolated queue. See `VALIDATION.txt` for the latest results and environment limits.

## Files and configuration

`app.py` contains the Flask API, authentication, schema initialization and demo seed; `schema.sql` defines all eleven tables and indexes; `tasks.py` configures Celery and the three jobs; `static/` contains the Vue UI and Bootstrap; `tests/` contains isolated workflow tests; `docs/project-report.html` is an editable five-page report draft with an ER diagram, also supplied as `docs/project-report.pdf`; `docs/presentation-guide.txt` contains a video/demo outline.

| Variable | Default / purpose |
|---|---|
| `EMP_INSTANCE` | `instance` beside app.py; absolute folder shared by all processes |
| `SECRET_KEY` | Generated once into instance/secret.key; optional explicit signing key |
| `ADMIN_EMAIL` | admin@emp.local; used only when creating the initial admin |
| `ADMIN_PASSWORD` | Admin@12345; used only when creating the initial admin |
| `EMP_TIMEZONE` | Asia/Kolkata |
| `REDIS_URL` | redis://127.0.0.1:6379/0 |
| `PORT` | 5000 |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_TLS`, `SMTP_USER`, `SMTP_PASSWORD`, `MAIL_FROM` | Optional mail delivery configuration |

No runtime database or generated secret is included in the submission ZIP. Create these on the target machine using the setup commands. Keep environment variables consistent across all three terminals. For a non-demo installation, set strong admin credentials **before** the first `init-db`, skip `seed-demo`, disable/remove the demo-account shortcuts, and use HTTPS with an appropriate Flask WSGI deployment. This package is designed for the local course demonstration requested by the brief; the included Flask development server binds only to localhost.

## Submission preparation

Open `docs/project-report.html`, fill in your name, roll number, email and presentation Drive URL, then print to A4 PDF with browser headers/footers disabled. The report has five explicit pages, including an honest AI-use declaration that you should adjust to reflect your actual use. The presentation and viva require your own recording and understanding; no student identity or video link has been fabricated. Review the declaration and learn the implementation before submission.

The ZIP is the single-file project submission. Include your finalized report/video link as your institution requires. Chart.js is MIT licensed. Vue is MIT licensed; Bootstrap is MIT licensed; their vendor files retain upstream license banners. Python dependencies retain their upstream licenses.

### Additional operations

| Method and endpoint | Role | Input and result |
| --- | --- | --- |
| POST /api/logout | Signed-in user | Send an empty object to revoke this session. |
| PATCH /api/notifications/read | Signed-in user | An ID marks an owned notification read. An empty object marks all owned notifications read. |
| GET /api/exams/{id}/activity | Admin | Returns dated examination, scheduling and assessment events. |
| POST /api/reports/monthly | Admin | Queues the previous calendar month and returns the task ID with HTTP 202. |
| GET /api/reports/monthly/{YYYY-MM} | Admin | Returns report content and actual delivery state. |

List endpoints accept optional positive page and per_page parameters (1–100). An unpaginated request returns the original array. A paginated request returns items, total, page and per_page. For evaluation, send a scores object keyed by criterion ID, optional criterion_remarks, overall remarks and draft. Drafts may omit criteria. Final submission requires every score and returns the direct total.

Result publication queues email in the same transaction as the score release. The worker and scheduler dispatch mail once per minute, retry failed deliveries up to five times and record attempts. Local outbox capture appears as “Captured locally”. “Sent” means SMTP accepted the message. Reminders cover the following 24 hours. Monthly reports cover the previous calendar month. Set EMP_REMINDER_HOUR and EMP_REPORT_HOUR to override the scheduled local hours.

Cached reads fall back to SQLite when Redis is offline. To demonstrate a cache hit, open the examination list twice while observing redis-cli MONITOR on the local Redis instance. Look for a SETEX on the first read and GET on the second. A successful mutation increments the institution database’s cache version. SQLite transactions remain authoritative for booking and publication.
