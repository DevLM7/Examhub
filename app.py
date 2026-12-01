"""Examination Management Portal. All timestamps use institution local time (Asia/Kolkata by default)."""
import json
import hashlib
import os
import secrets
import sqlite3
import uuid
from datetime import datetime, timedelta
from functools import wraps
from pathlib import Path
from zoneinfo import ZoneInfo

import jwt
import redis
from flask import Blueprint, Flask, g, jsonify, request, send_file
from examhub_data import migrate
from change_requests import change_request_routes
from werkzeug.security import check_password_hash, generate_password_hash

ROOT = Path(__file__).resolve().parent


def now():
    return datetime.now(ZoneInfo(os.getenv('EMP_TIMEZONE', 'Asia/Kolkata'))).replace(tzinfo=None, microsecond=0)


def stamp(value):
    try:
        parsed = datetime.fromisoformat(str(value))
        if parsed.tzinfo is not None:
            fail('Use institution-local dates and times without a timezone offset.')
        return parsed.isoformat(timespec='seconds')
    except (ValueError, TypeError):
        fail('Enter a valid date and time.')


def fail(message, status=400):
    from werkzeug.exceptions import HTTPException
    error = HTTPException(description=message)
    error.code = status
    raise error


def create_app(config=None):
    app = Flask(__name__, static_folder='static', static_url_path='/static')
    instance = Path((config or {}).get('INSTANCE', os.getenv('EMP_INSTANCE', str(ROOT / 'instance'))))
    instance.mkdir(parents=True, exist_ok=True)
    secret_file = instance / 'secret.key'
    configured_secret = (config or {}).get('SECRET_KEY') or os.getenv('SECRET_KEY')
    if not configured_secret and not secret_file.exists():
        secret_file.write_text(secrets.token_hex(32), encoding='utf8')
    app.config.update(SECRET_KEY=configured_secret or secret_file.read_text(),
                      DATABASE=str(instance / 'emp.sqlite3'), INSTANCE=str(instance),
                      REDIS_URL=os.getenv('REDIS_URL', 'redis://127.0.0.1:6379/0'), TESTING=False)
    if config:
        app.config.update(config)
    cache = redis.Redis.from_url(app.config['REDIS_URL'], socket_connect_timeout=.3, socket_timeout=.3)
    prefix = 'emp:' + hashlib.sha256(str(Path(app.config['DATABASE']).resolve()).encode()).hexdigest()[:16]

    public = Blueprint('auth', __name__)
    academic = Blueprint('academic', __name__)
    scheduling = Blueprint('scheduling', __name__)
    operations = Blueprint('operations', __name__)

    def db():
        if 'db' not in g:
            g.db = sqlite3.connect(app.config['DATABASE'], timeout=15, isolation_level=None)
            g.db.row_factory = sqlite3.Row
            g.db.execute('PRAGMA foreign_keys=ON')
            g.db.execute('PRAGMA journal_mode=WAL')
        return g.db

    def rows(sql, args=()):
        return [dict(r) for r in db().execute(sql, args).fetchall()]

    def one(sql, args=()):
        result = rows(sql, args)
        if not result:
            fail('Record not found.', 404)
        return result[0]

    def invalidate():
        try:
            cache.incr(prefix + ':version')
        except redis.RedisError:
            pass

    def cached(key, query, ttl=60):
        try:
            version = cache.get(prefix + ':version') or b'0'
            key = f'{prefix}:{version.decode()}:{key}'
            value = cache.get(key)
            if value:
                return json.loads(value)
            value = query()
            cache.setex(key, ttl, json.dumps(value))
            return value
        except (redis.RedisError, json.JSONDecodeError, UnicodeDecodeError):
            return query()

    def auth(*roles):
        def decorate(fn):
            @wraps(fn)
            def wrapped(*args, **kwargs):
                try:
                    token = request.headers.get('Authorization', '').removeprefix('Bearer ')
                    payload = jwt.decode(token, app.config['SECRET_KEY'], algorithms=['HS256'], options={'require': ['sub','exp']})
                    if payload.get('jti') and rows('SELECT token_id FROM revoked_tokens WHERE token_id=?', (payload['jti'],)):
                        fail('Please log in again.', 401)
                    g.token = payload
                    if not isinstance(payload.get('sub'), str) or not payload['sub'].isdigit():
                        fail('Please log in again.', 401)
                    found = rows('SELECT id,name,email,role,department,contact,active FROM users WHERE id=?', (payload['sub'],))
                    if not found:
                        fail('Please log in again.', 401)
                    g.user = found[0]
                except (jwt.PyJWTError, KeyError):
                    fail('Please log in again.', 401)
                if not g.user['active']:
                    fail('Your account is inactive.', 403)
                if roles and g.user['role'] not in roles:
                    fail('You do not have permission for this action.', 403)
                return fn(*args, **kwargs)
            return wrapped
        return decorate

    def data(*required):
        value = request.get_json(silent=True)
        if not isinstance(value, dict):
            fail('A JSON object is required.')
        for key in required:
            if key not in value or value[key] is None or (isinstance(value[key], str) and not value[key].strip()):
                fail(f'{key.replace("_", " ").capitalize()} is required.')
        text_fields = {'name','email','password','department','contact','code','description','status','type','instructions','meeting_link','location','remarks','enrollment','program','academic_year','additional_info','employee_id','reason'}
        for key in text_fields.intersection(value):
            if not isinstance(value[key], str):
                fail(f'{key.replace("_", " ").capitalize()} must be text.')
            if len(value[key]) > (5000 if key in {'description','remarks','instructions'} else 1024 if key=='password' else 300):
                fail(f'{key.replace("_", " ").capitalize()} is too long.')
            if key != 'password':
                value[key] = value[key].strip()
        for key in {'course_id','exam_id','slot_id','examiner_id'}.intersection(value):
            value[key] = number(value[key], key.replace('_',' ').capitalize(), 1, True)
        if 'active' in value:
            if value['active'] not in (0,1,False,True,'0','1'):
                fail('Active must be 0 or 1.')
            value['active'] = int(value['active'])
        if 'examiner_ids' in value and not isinstance(value['examiner_ids'],list):
            fail('Examiner IDs must be a list.')
        return value

    def number(value, label, minimum=0, integer=False):
        try:
            if isinstance(value, bool):
                raise ValueError
            result = float(value)
            import math
            if not math.isfinite(result) or result < minimum or (integer and (result != int(result) or result>2147483647)):
                raise ValueError
            return int(result) if integer else result
        except (ValueError, TypeError, OverflowError):
            fail(f'{label} must be a valid number of at least {minimum}.')

    def audit(action, detail):
        db().execute('INSERT INTO audit(actor_id,action,detail,created_at) VALUES(?,?,?,?)', (g.user['id'], action, str(detail), now().isoformat()))
        if not db().in_transaction:
            invalidate()

    def notify(user_id, message):
        db().execute('INSERT INTO notifications(user_id,message,created_at) VALUES(?,?,?)', (user_id, message, now().isoformat()))

    def sync_slot(slot_id):
        db().execute("UPDATE slots SET status=CASE WHEN (SELECT COUNT(*) FROM bookings WHERE slot_id=? AND status!='Cancelled')>=capacity THEN 'Full' ELSE 'Available' END WHERE id=? AND status IN ('Available','Full')", (slot_id, slot_id))

    def window(exam, stage):
        state = 'Slot Creation' if stage == 'slot' else 'Booking Open'
        if exam['published'] or exam['status'] != state or not exam[f'{stage}_start'] <= now().isoformat() < exam[f'{stage}_end']:
            fail(f'The {stage} window is closed.')

    @app.teardown_appcontext
    def close(_):
        connection = g.pop('db', None)
        if connection:
            if connection.in_transaction:
                connection.rollback()
            connection.close()

    @app.errorhandler(Exception)
    def error(exc):
        from werkzeug.exceptions import HTTPException
        if 'db' in g and g.db.in_transaction:
            g.db.rollback()
        if isinstance(exc, HTTPException):
            return jsonify(error=exc.description), exc.code
        if isinstance(exc, sqlite3.IntegrityError):
            return jsonify(error='This change conflicts with an existing record or examination history.'), 409
        if isinstance(exc,sqlite3.OperationalError) and 'locked' in str(exc).lower():
            return jsonify(error='Another request is updating the schedule. Please try again.'),503
        app.logger.exception('Request failed')
        return jsonify(error='An unexpected server error occurred.'), 500

    @app.after_request
    def headers(response):
        if request.method=='GET' and 'page' in request.args and response.status_code==200 and response.is_json:
            items=response.get_json()
            if isinstance(items,list):
                try:
                    page=int(request.args['page'])
                    size=int(request.args.get('per_page',25))
                    if page<1 or not 1<=size<=100: raise ValueError
                    response.set_data(app.json.dumps(dict(items=items[(page-1)*size:page*size],total=len(items),page=page,per_page=size)))
                except ValueError:
                    response.set_data(app.json.dumps(dict(error='Choose a positive page and a page size from 1 to 100.')))
                    response.status_code=400
        if request.path.startswith('/api/'):
            response.headers['Cache-Control'] = 'no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'DENY'
        return response

    @app.get('/')
    def index():
        return app.send_static_file('index.html')

    @public.post('/api/register')
    def register():
        d = data('name', 'email', 'password')
        db().execute('BEGIN IMMEDIATE')
        uid = create_user(d, 'student')
        db().execute('INSERT INTO student_profiles VALUES(?,?,?,?,?)',(uid,d.get('enrollment') or None,d.get('academic_year',''),d.get('program',''),d.get('additional_info','')))
        db().commit()
        return jsonify(message='Account created. You can now log in.'), 201

    def create_user(d, role):
        email = d['email'].strip().lower()
        if '@' not in email or '.' not in email.split('@')[-1] or len(email) > 254:
            fail('Enter a valid email address.')
        if not isinstance(d['password'], str) or len(d['password']) < 8:
            fail('Password must contain at least 8 characters.')
        return db().execute('INSERT INTO users(name,email,password,role,department,contact,created_at) VALUES(?,?,?,?,?,?,?)',
                            (d['name'].strip(), email, generate_password_hash(d['password']), role,
                             d.get('department', ''), d.get('contact', ''), now().isoformat())).lastrowid

    @public.post('/api/login')
    def login():
        d = data('email', 'password')
        found = rows('SELECT * FROM users WHERE email=?', (d['email'].strip(),))
        if not found or not check_password_hash(found[0]['password'], d['password']) or not found[0]['active']:
            fail('Invalid email or password.', 401)
        user = found[0]
        user['last_login'] = now().isoformat()
        db().execute('UPDATE users SET last_login=? WHERE id=?', (user['last_login'],user['id']))
        token = jwt.encode({'sub': str(user['id']), 'jti': str(uuid.uuid4()), 'exp': datetime.now(ZoneInfo('UTC')) + timedelta(hours=8)}, app.config['SECRET_KEY'], algorithm='HS256')
        del user['password']
        return jsonify(token=token, user=user)

    @public.post('/api/logout')
    @auth()
    def logout():
        if g.token.get('jti'):
            db().execute('INSERT OR IGNORE INTO revoked_tokens VALUES(?,?)',(g.token['jti'],g.token['exp']))
            db().execute('DELETE FROM revoked_tokens WHERE expires_at<?',(int(datetime.now().timestamp()),))
        return jsonify(message='Signed out.')

    def profile_fields(user):
        if user['role']=='student':
            records=rows('SELECT enrollment,program,academic_year,additional_info FROM student_profiles WHERE user_id=?',(user['id'],))
        elif user['role']=='examiner':
            records=rows('SELECT employee_id FROM examiner_profiles WHERE user_id=?',(user['id'],))
        else:
            records=[]
        return {key:(value or '') for key,value in records[0].items()} if records else {}

    @public.route('/api/me', methods=['GET', 'PUT'])
    @auth()
    def me():
        if request.method == 'PUT':
            d = data('name')
            if d.get('password') and len(d['password']) < 8:
                fail('Password must contain at least 8 characters.')
            db().execute('BEGIN IMMEDIATE')
            db().execute('UPDATE users SET name=?,department=?,contact=? WHERE id=?', (d['name'].strip(), d.get('department', ''), d.get('contact', ''), g.user['id']))
            if d.get('password'):
                db().execute('UPDATE users SET password=? WHERE id=?', (generate_password_hash(d['password']), g.user['id']))
            if g.user['role']=='student':
                profile=profile_fields(g.user)
                profile.update({key:d[key] for key in ('enrollment','program','academic_year','additional_info') if key in d})
                db().execute('INSERT INTO student_profiles VALUES(?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET enrollment=excluded.enrollment,program=excluded.program,academic_year=excluded.academic_year,additional_info=excluded.additional_info',
                             (g.user['id'],profile.get('enrollment') or None,profile.get('academic_year',''),profile.get('program',''),profile.get('additional_info','')))
            audit('profile.updated', g.user['id'])
            db().commit()
            invalidate()
        return jsonify(one('SELECT id,name,email,role,department,contact,active,last_login FROM users WHERE id=?', (g.user['id'],)) | profile_fields(g.user))

    @academic.route('/api/users', methods=['GET', 'POST'])
    @auth('admin')
    def users():
        if request.method == 'POST':
            d = data('name', 'email', 'password')
            db().execute('BEGIN IMMEDIATE')
            uid = create_user(d, 'examiner')
            db().execute('INSERT INTO examiner_profiles VALUES(?,?)',(uid,d.get('employee_id') or None))
            db().commit()
            audit('examiner.created', uid)
            return jsonify(id=uid), 201
        return jsonify(rows('SELECT u.id,u.name,u.email,u.role,u.department,u.contact,u.active,sp.enrollment,sp.program,sp.academic_year,ep.employee_id FROM users u LEFT JOIN student_profiles sp ON sp.user_id=u.id LEFT JOIN examiner_profiles ep ON ep.user_id=u.id WHERE u.name LIKE ? OR u.email LIKE ? OR sp.enrollment LIKE ? ORDER BY u.role,u.name', ('%' + request.args.get('q', '') + '%',) * 3))

    @academic.put('/api/users/<int:uid>')
    @auth('admin')
    def edit_user(uid):
        d = data('name', 'active')
        target = one('SELECT * FROM users WHERE id=?', (uid,))
        if target['role'] == 'admin':
            fail('The administrator account cannot be disabled or edited here.')
        db().execute('BEGIN IMMEDIATE')
        if target['role']=='examiner' and not d['active'] and rows("SELECT b.id FROM bookings b JOIN slots s ON s.id=b.slot_id WHERE s.examiner_id=? AND b.status='Booked'",(uid,)):
            fail('Reassign this examiner’s unresolved bookings before deactivating the account.',409)
        if target['role']=='examiner' and 'employee_id' in d:
            db().execute('INSERT INTO examiner_profiles VALUES(?,?) ON CONFLICT(user_id) DO UPDATE SET employee_id=excluded.employee_id',(uid,d['employee_id'] or None))
        db().execute('UPDATE users SET name=?,department=?,contact=?,active=? WHERE id=?', (d['name'], d.get('department', ''), d.get('contact', ''), d['active'], uid))
        audit('user.updated', uid)
        db().commit()
        invalidate()
        return jsonify(message='User updated.')

    @academic.route('/api/courses', methods=['GET', 'POST'])
    @auth()
    def courses():
        if request.method == 'POST':
            if g.user['role'] != 'admin':
                fail('Administrator access required.', 403)
            d = data('code', 'name')
            if d.get('status', 'Active') not in ('Active','Inactive'):
                fail('Choose a valid course status.')
            cid = db().execute('INSERT INTO courses(code,name,description,status) VALUES(?,?,?,?)', (d['code'].strip().upper(), d['name'], d.get('description', ''), d.get('status', 'Active'))).lastrowid
            audit('course.created', cid)
            return jsonify(id=cid), 201
        return jsonify(rows('SELECT * FROM courses ORDER BY code'))

    @academic.route('/api/courses/<int:cid>', methods=['PUT', 'DELETE'])
    @auth('admin')
    def course_detail(cid):
        one('SELECT id FROM courses WHERE id=?', (cid,))
        if request.method == 'DELETE':
            db().execute('DELETE FROM courses WHERE id=?', (cid,))
        else:
            d = data('code', 'name', 'status')
            if d['status'] not in ('Active','Inactive'):
                fail('Choose a valid course status.')
            db().execute('UPDATE courses SET code=?,name=?,description=?,status=? WHERE id=?', (d['code'].upper(), d['name'], d.get('description', ''), d['status'], cid))
        audit('course.changed', cid)
        return jsonify(message='Course updated.')

    @academic.route('/api/exams', methods=['GET', 'POST'])
    @auth()
    def exams():
        if request.method == 'POST':
            if g.user['role'] != 'admin':
                fail('Administrator access required.', 403)
            return save_exam()
        def query():
            return rows('SELECT e.*,c.code,c.name AS course_name FROM exams e JOIN courses c ON c.id=e.course_id ORDER BY e.id DESC')
        result = cached('exams', query, 300)
        if g.user['role'] == 'examiner':
            assigned = {r['exam_id'] for r in rows('SELECT exam_id FROM assignments WHERE examiner_id=?', (g.user['id'],))}
            result = [r for r in result if r['id'] in assigned]
        if g.user['role'] == 'student':
            result = [r for r in result if r['status'] != 'Draft']
        q = request.args.get('q', '').lower()
        result = [r for r in result if q in (r['name'] + ' ' + r['code'] + ' ' + r['type']).lower() and (not request.args.get('status') or r['status'] == request.args['status'])]
        current = now().isoformat()
        assignments = rows('SELECT exam_id,examiner_id FROM assignments')
        for r in result:
            r['examiner_ids'] = [a['examiner_id'] for a in assignments if a['exam_id']==r['id']]
            r['booking_open'] = not r['published'] and r['status']=='Booking Open' and r['booking_start'] <= current < r['booking_end']
            r['slot_creation_open'] = not r['published'] and r['status']=='Slot Creation' and r['slot_start'] <= current < r['slot_end']
        return jsonify(result)

    def save_exam(eid=None):
        d = data('course_id', 'name', 'type', 'duration', 'max_marks', 'slot_start', 'slot_end', 'booking_start', 'booking_end', 'status')
        if d['type'] not in ('Viva','Practical','Project Demo','Assessment') or d['status'] not in ('Draft','Slot Creation','Booking Open','Closed','Completed'):
            fail('Choose a valid examination type and status.')
        if not eid and d['status']!='Draft':
            fail('Create an examination in Draft, then open slot creation.')
        duration = number(d['duration'], 'Duration', 1, True)
        maximum = number(d['max_marks'], 'Maximum marks', 1)
        db().execute('BEGIN IMMEDIATE')
        times = [stamp(d[k]) for k in ('slot_start', 'slot_end', 'booking_start', 'booking_end')]
        if not times[0] < times[1] <= times[2] < times[3]:
            fail('Timelines must follow: slot start < slot end <= booking start < booking end.')
        course = one('SELECT * FROM courses WHERE id=?', (d['course_id'],))
        old = one('SELECT * FROM exams WHERE id=?', (eid,)) if eid else None
        if course['status'] != 'Active' and (not old or old['course_id']!=d['course_id']):
            fail('Choose an active course.')
        if eid and rows('SELECT id FROM evaluations WHERE booking_id IN (SELECT id FROM bookings WHERE exam_id=?)', (eid,)):
            if maximum != old['max_marks']:
                fail('Maximum marks cannot change after evaluation.')
        if old and old['published'] and (d['status']!='Completed' or any(times[i]!=old[k] for i,k in enumerate(('slot_start','slot_end','booking_start','booking_end'))) or duration!=old['duration'] or d['course_id']!=old['course_id'] or d['type']!=old['type']):
            fail('Published examinations cannot be reopened or have their assessment configuration changed.')
        period_start = stamp(d['exam_start']) if d.get('exam_start') else (old['exam_start'] if old else None)
        period_end = stamp(d['exam_end']) if d.get('exam_end') else (old['exam_end'] if old else None)
        if not old and not (period_start and period_end):
            fail('Provide the examination period start and end.')
        if bool(period_start)!=bool(period_end) or (period_start and not times[3] < period_start < period_end):
            fail('The examination period must start after booking closes and have an end after its start.')
        if old and d['status']!=old['status']:
            transitions={'Draft':{'Slot Creation'},'Slot Creation':{'Draft','Booking Open','Closed'},
                         'Booking Open':{'Closed'},'Closed':{'Slot Creation','Booking Open','Completed'},'Completed':set()}
            if d['status'] not in transitions[old['status']]:
                fail('Choose the next permitted lifecycle phase.')
            if d['status']=='Completed' and rows("SELECT id FROM slots WHERE exam_id=? AND status NOT IN ('Cancelled','Completed')",(eid,)):
                fail('Complete or cancel the remaining sessions first.')
            if d['status']=='Slot Creation' and rows('SELECT id FROM bookings WHERE exam_id=?',(eid,)):
                fail('A booked examination cannot return to slot creation.')
        if old and old['status']=='Completed' and d['status']!='Completed':
            fail('Completed examinations cannot be reopened.')
        if old and d['status'] in ('Draft','Slot Creation') and old['status'] in ('Booking Open','Closed') and rows('SELECT id FROM bookings WHERE exam_id=?',(eid,)):
            fail('Slot creation cannot be reopened after bookings exist.')
        if eid:
            for s in rows("SELECT * FROM slots WHERE exam_id=? AND status!='Cancelled'", (eid,)):
                if s['starts_at']<=times[3] and (times[3]!=old['booking_end'] or period_start!=old['exam_start'] or period_end!=old['exam_end']):
                    fail('Booking must close before every existing slot. Review the slot schedule.')
                if period_start and (s['starts_at']<period_start or s['ends_at']>period_end):
                    fail('An existing slot is outside the proposed examination period.')
                if datetime.fromisoformat(s['ends_at'])-datetime.fromisoformat(s['starts_at']) < timedelta(minutes=duration):
                    fail('Duration exceeds the length of an existing slot.')
        values = (d['course_id'], d['name'], d['type'], duration, maximum, *times, d['status'], d.get('instructions', ''))
        if eid:
            one('SELECT id FROM exams WHERE id=?', (eid,))
            db().execute('UPDATE exams SET course_id=?,name=?,type=?,duration=?,max_marks=?,slot_start=?,slot_end=?,booking_start=?,booking_end=?,status=?,instructions=? WHERE id=?', (*values, eid))
        else:
            eid = db().execute('INSERT INTO exams(course_id,name,type,duration,max_marks,slot_start,slot_end,booking_start,booking_end,status,instructions) VALUES(?,?,?,?,?,?,?,?,?,?,?)', values).lastrowid
        db().execute('UPDATE exams SET description=?,exam_start=?,exam_end=? WHERE id=?',
                     (d.get('description',old['description'] if old else ''),period_start,period_end,eid))
        if 'criteria' in d:
            save_rubric_rows(eid, maximum, d['criteria'])
        if 'examiner_ids' in d:
            ids = {number(i, 'Examiner ID', 1, True) for i in d['examiner_ids']}
            for uid in ids:
                one("SELECT id FROM users WHERE id=? AND role='examiner' AND active=1", (uid,))
            current_slots = rows("SELECT DISTINCT examiner_id FROM slots WHERE exam_id=? AND status!='Cancelled'", (eid,))
            if any(s['examiner_id'] not in ids for s in current_slots):
                fail('Reassign existing slots before removing an examiner.')
            previous = {row['examiner_id'] for row in rows('SELECT examiner_id FROM assignments WHERE exam_id=?',(eid,))}
            for uid in previous - ids:
                db().execute('DELETE FROM assignments WHERE exam_id=? AND examiner_id=?',(eid,uid))
            for uid in ids - previous:
                db().execute('INSERT INTO assignments(exam_id,examiner_id) VALUES(?,?)',(eid,uid))
                notify(uid,f'Examination assigned: {d["name"]}.')
        if old and old['status']!=d['status']:
            for record in rows("SELECT examiner_id AS uid FROM assignments WHERE exam_id=? UNION SELECT student_id FROM bookings WHERE exam_id=? AND status!='Cancelled'",(eid,eid)):
                notify(record['uid'],f'{d["name"]} is now {d["status"]}.')
        audit('exam.saved', eid)
        db().commit()
        invalidate()
        return jsonify(id=eid), 200

    @academic.route('/api/exams/<int:eid>', methods=['GET', 'PUT', 'DELETE'])
    @auth()
    def exam_detail(eid):
        exam = one('SELECT * FROM exams WHERE id=?', (eid,))
        if request.method == 'GET':
            if g.user['role'] == 'student' and exam['status'] == 'Draft':
                fail('Examination is not available.', 403)
            if g.user['role'] == 'examiner':
                one('SELECT * FROM assignments WHERE exam_id=? AND examiner_id=?', (eid, g.user['id']))
            exam=cached(f'exam:{eid}',lambda:one('SELECT * FROM exams WHERE id=?',(eid,)),300)
            exam['examiner_ids'] = [r['examiner_id'] for r in rows('SELECT examiner_id FROM assignments WHERE exam_id=?', (eid,))]
            return jsonify(exam)
        if g.user['role'] != 'admin':
            fail('Administrator access required.', 403)
        if request.method == 'PUT':
            return save_exam(eid)
        db().execute('DELETE FROM exams WHERE id=?', (eid,))
        audit('exam.deleted', eid)
        return jsonify(message='Examination deleted.')

    @academic.get('/api/exams/<int:eid>/activity')
    @auth('admin')
    def exam_activity(eid):
        one('SELECT id FROM exams WHERE id=?',(eid,))
        return jsonify(rows("""SELECT a.action,a.detail,a.created_at,a.reason,u.name AS actor FROM audit a
            LEFT JOIN users u ON u.id=a.actor_id
            WHERE (a.action IN ('exam.saved','rubric.saved','results.published') AND a.detail=CAST(? AS TEXT))
            OR (a.action LIKE 'slot.%' AND CAST(a.detail AS INTEGER) IN (SELECT id FROM slots WHERE exam_id=?))
            OR ((a.action LIKE 'booking.%' OR a.action LIKE 'evaluation.%') AND CAST(a.detail AS INTEGER) IN (SELECT id FROM bookings WHERE exam_id=?))
            ORDER BY a.id DESC""",(eid,eid,eid)))

    @academic.route('/api/exams/<int:eid>/rubrics', methods=['GET', 'PUT'])
    @auth()
    def rubrics(eid):
        exam = one('SELECT * FROM exams WHERE id=?', (eid,))
        if g.user['role'] == 'student' and exam['status'] == 'Draft':
            fail('Examination is not available.', 403)
        if g.user['role'] == 'examiner':
            one('SELECT * FROM assignments WHERE exam_id=? AND examiner_id=?', (eid, g.user['id']))
        if request.method == 'GET':
            return jsonify(cached(f'rubrics:{eid}', lambda: rows('SELECT * FROM rubrics WHERE exam_id=? ORDER BY display_order,id', (eid,)),600))
        if g.user['role'] != 'admin':
            fail('Administrator access required.', 403)
        d = data('criteria')
        db().execute('BEGIN IMMEDIATE')
        save_rubric_rows(eid,one('SELECT max_marks FROM exams WHERE id=?',(eid,))['max_marks'],d['criteria'])
        audit('rubric.updated', eid)
        db().commit()
        invalidate()
        return jsonify(message='Rubric saved.')

    def save_rubric_rows(eid, maximum, criteria):
        if not isinstance(criteria, list) or not criteria:
            fail('Add at least one rubric criterion.')
        clean = []
        for c in criteria:
            if not isinstance(c,dict) or not isinstance(c.get('name'),str) or not c['name'].strip():
                fail('Criterion name is required.')
            if not isinstance(c.get('description',''),str):
                fail('Criterion description must be text.')
            if len(c['name'])>300 or len(c.get('description',''))>5000:
                fail('Criterion text is too long.')
            clean.append((eid, c['name'], number(c.get('max_marks'), 'Criterion marks', .01), number(c.get('weight'), 'Weight', .01), c.get('description', '')))
        if abs(sum(c[2] for c in clean) - maximum) > .01:
            fail(f'Criterion maxima must add up to {maximum:g} marks.')
        if abs(sum(c[3] for c in clean) - 100) > .05:
            fail('Rubric weights must total 100%.')
        if any(abs(c[2]/maximum*100-c[3])>.05 for c in clean):
            fail('Each weight must correspond to its share of maximum marks.')
        if rows('SELECT id FROM evaluations WHERE booking_id IN (SELECT id FROM bookings WHERE exam_id=?)', (eid,)):
            fail('Rubrics are locked after the first evaluation.')
        db().execute('DELETE FROM rubrics WHERE exam_id=?', (eid,))
        db().executemany('INSERT INTO rubrics(exam_id,name,max_marks,weight,description,display_order) VALUES(?,?,?,?,?,?)',
                         [(*criterion,index) for index,criterion in enumerate(clean)])

    SLOT_QUERY = '''SELECT s.*,e.name AS exam_name,e.booking_start,e.booking_end,e.status AS exam_status,e.duration,e.published,
                        c.code,c.status AS course_status,u.name AS examiner,u.active AS examiner_active,
                        s.capacity-(SELECT COUNT(*) FROM bookings b WHERE b.slot_id=s.id AND b.status!='Cancelled') AS available_seats
                    FROM slots s JOIN exams e ON e.id=s.exam_id JOIN courses c ON c.id=e.course_id JOIN users u ON u.id=s.examiner_id'''

    @scheduling.route('/api/slots', methods=['GET', 'POST'])
    @auth()
    def slots():
        if request.method == 'POST':
            if g.user['role'] not in ('admin', 'examiner'):
                fail('Examiner access required.', 403)
            return save_slot()
        result = cached('slots', lambda: rows(SLOT_QUERY + ' ORDER BY s.starts_at'))
        if g.user['role'] == 'examiner':
            result = [r for r in result if r['examiner_id'] == g.user['id']]
        elif g.user['role'] == 'student':
            result = [r for r in result if r['exam_status'] != 'Draft']
        if request.args.get('exam_id'):
            result = [r for r in result if str(r['exam_id']) == request.args['exam_id']]
        current = now().isoformat()
        for r in result:
            r['can_book'] = not r['published'] and r['course_status']=='Active' and bool(r['examiner_active']) and r['exam_status']=='Booking Open' and r['booking_start'] <= current < r['booking_end'] and r['starts_at']>max(current,r['booking_end']) and r['status']=='Available' and r['available_seats']>0
        return jsonify(result)

    def save_slot(sid=None):
        d = data('exam_id', 'starts_at', 'ends_at', 'capacity')
        db().execute('BEGIN IMMEDIATE')
        exam = one('SELECT * FROM exams WHERE id=?', (d['exam_id'],))
        old = one('SELECT * FROM slots WHERE id=?', (sid,)) if sid else None
        if exam['published'] or exam['status']=='Completed' or (old and old['status'] in ('Cancelled','Completed')):
            fail('Completed, published or cancelled schedules cannot be changed.')
        if old and old['exam_id'] != int(d['exam_id']):
            fail('A slot cannot move to another examination.')
        examiner_id = g.user['id'] if g.user['role'] == 'examiner' else number(d.get('examiner_id'), 'Examiner ID', 1, True)
        if g.user['role'] == 'examiner':
            window(exam, 'slot')
            if old and old['examiner_id'] != g.user['id']:
                fail('You can edit only your own slots.', 403)
            if old and rows("SELECT id FROM bookings WHERE slot_id=? AND status!='Cancelled'", (sid,)):
                fail('Booked slots can only be changed by an administrator.')
        one("SELECT u.id FROM users u JOIN assignments a ON a.examiner_id=u.id WHERE a.exam_id=? AND u.id=? AND u.role='examiner' AND u.active=1", (exam['id'], examiner_id))
        start, end = stamp(d['starts_at']), stamp(d['ends_at'])
        if start <= exam['booking_end']:
            fail(f'Start the slot after student booking closes on {exam["booking_end"].replace("T"," ")}.')
        if exam['exam_start'] and (start < exam['exam_start'] or end > exam['exam_end']):
            fail('The slot is outside the examination period.')
        if start <= now().isoformat():
            fail('Choose a slot start in the future.')
        if datetime.fromisoformat(end) - datetime.fromisoformat(start) < timedelta(minutes=exam['duration']):
            fail(f'The slot must last at least {exam["duration"]} minutes.')
        capacity = number(d['capacity'], 'Capacity', 1, True)
        if d.get('meeting_link'):
            from urllib.parse import urlsplit
            try:
                link = urlsplit(d['meeting_link'])
            except ValueError:
                fail('Meeting link must be a valid HTTP or HTTPS URL.')
            if link.scheme not in ('http','https') or not link.netloc:
                fail('Meeting link must be a valid HTTP or HTTPS URL.')
        if rows("SELECT id FROM slots WHERE examiner_id=? AND status!='Cancelled' AND id!=? AND starts_at<? AND ends_at>?", (examiner_id, sid or 0, end, start)):
            fail('This examiner already has an overlapping slot.', 409)
        if sid:
            occupants = rows("SELECT student_id FROM bookings WHERE slot_id=? AND status!='Cancelled'", (sid,))
            if capacity < len(occupants):
                fail('Capacity cannot be less than the number of existing bookings.')
            if rows('SELECT ev.id FROM evaluations ev JOIN bookings b ON b.id=ev.booking_id WHERE b.slot_id=?', (sid,)):
                fail('An evaluated slot cannot be rescheduled or reassigned.')
            for b in occupants:
                if rows("SELECT b.id FROM bookings b JOIN slots s ON s.id=b.slot_id WHERE b.student_id=? AND b.status!='Cancelled' AND s.id!=? AND s.starts_at<? AND s.ends_at>?", (b['student_id'], sid, end, start)):
                    fail('The change overlaps a booked student examination.')
            db().execute('UPDATE slots SET examiner_id=?,starts_at=?,ends_at=?,capacity=?,meeting_link=?,location=? WHERE id=?', (examiner_id, start, end, capacity, d.get('meeting_link', ''), d.get('location', ''), sid))
            if examiner_id!=old['examiner_id']:
                for uid in (examiner_id,old['examiner_id']):
                    notify(uid,f'Examiner assignment changed for {exam["name"]} at {start}. Please review your schedule.')
            for b in occupants:
                notify(b['student_id'], f'{exam["name"]} has been rescheduled or updated. Check your booking.')
        else:
            sid = db().execute('INSERT INTO slots(exam_id,examiner_id,starts_at,ends_at,capacity,meeting_link,location) VALUES(?,?,?,?,?,?,?)', (exam['id'], examiner_id, start, end, capacity, d.get('meeting_link', ''), d.get('location', ''))).lastrowid
        sync_slot(sid)
        audit('slot.saved', sid)
        if old:
            fields=('examiner_id','starts_at','ends_at','capacity','location','meeting_link')
            latest=one('SELECT * FROM slots WHERE id=?',(sid,))
            db().execute("UPDATE audit SET entity_type='slot',entity_id=?,previous_values=?,updated_values=?,reason=? WHERE id=last_insert_rowid()",
                         (sid,json.dumps({k:old[k] for k in fields}),json.dumps({k:latest[k] for k in fields}),d.get('reason','')))
        db().commit()
        invalidate()
        return jsonify(id=sid)

    @scheduling.route('/api/slots/<int:sid>', methods=['PUT', 'DELETE'])
    @auth('admin', 'examiner')
    def slot_detail(sid):
        if request.method == 'PUT':
            return save_slot(sid)
        db().execute('BEGIN IMMEDIATE')
        slot = one('SELECT * FROM slots WHERE id=?', (sid,))
        exam = one('SELECT * FROM exams WHERE id=?', (slot['exam_id'],))
        if exam['published'] or slot['status']=='Completed':
            fail('A completed or published slot cannot be cancelled.')
        if g.user['role'] == 'examiner':
            if slot['examiner_id'] != g.user['id']:
                fail('You can cancel only your own slots.', 403)
            window(exam, 'slot')
        if rows("SELECT id FROM bookings WHERE slot_id=? AND status!='Cancelled'", (sid,)):
            fail('Move or cancel all active bookings before cancelling this slot.')
        db().execute("UPDATE slots SET status='Cancelled' WHERE id=?", (sid,))
        audit('slot.cancelled', sid)
        db().commit()
        invalidate()
        return jsonify(message='Slot cancelled; history retained.')

    BOOKING_QUERY = '''SELECT b.*,e.name AS exam_name,e.type,e.booking_end,e.max_marks,e.published,c.code,c.name AS course_name,
                            s.starts_at,s.ends_at,s.examiner_id,s.meeting_link,s.location,u.name AS examiner,
                            st.name AS student,st.email AS student_email,sp.enrollment,e.instructions,e.published_at,
                            CASE WHEN ev.status='Final' THEN ev.total END AS marks,ev.remarks,ev.scores,ev.status AS evaluation_status
                       FROM bookings b JOIN exams e ON e.id=b.exam_id JOIN courses c ON c.id=e.course_id
                       JOIN slots s ON s.id=b.slot_id JOIN users u ON u.id=s.examiner_id
                       JOIN users st ON st.id=b.student_id LEFT JOIN student_profiles sp ON sp.user_id=b.student_id LEFT JOIN evaluations ev ON ev.booking_id=b.id'''

    @scheduling.route('/api/bookings', methods=['GET', 'POST'])
    @auth()
    def bookings():
        if request.method == 'POST':
            if g.user['role'] != 'student':
                fail('Only students can book slots.', 403)
            d = data('slot_id')
            db().execute('BEGIN IMMEDIATE')
            slot = one('SELECT * FROM slots WHERE id=?', (d['slot_id'],))
            exam = one('SELECT * FROM exams WHERE id=?', (slot['exam_id'],))
            window(exam, 'booking')
            if slot['starts_at'] <= exam['booking_end']:
                fail('Booking must close before this session. Ask the administrator to update its schedule.',409)
            if not one('SELECT active FROM users WHERE id=?',(slot['examiner_id'],))['active'] or one('SELECT status FROM courses WHERE id=?',(exam['course_id'],))['status']!='Active':
                fail('This examiner or course is currently inactive.',409)
            if slot['status'] != 'Available' or slot['starts_at'] <= now().isoformat():
                fail('This slot is unavailable.', 409)
            if one("SELECT COUNT(*) AS n FROM bookings WHERE slot_id=? AND status!='Cancelled'", (slot['id'],))['n'] >= slot['capacity']:
                fail('This slot is full.', 409)
            if rows("SELECT b.id FROM bookings b JOIN slots s ON s.id=b.slot_id WHERE b.student_id=? AND b.status!='Cancelled' AND s.starts_at<? AND s.ends_at>?", (g.user['id'], slot['ends_at'], slot['starts_at'])):
                fail('This slot overlaps one of your existing bookings.', 409)
            bid = db().execute('INSERT INTO bookings(student_id,slot_id,exam_id,created_at) VALUES(?,?,?,?)', (g.user['id'], slot['id'], exam['id'], now().isoformat())).lastrowid
            sync_slot(slot['id'])
            notify(g.user['id'], f'Booking confirmed: {exam["name"]} on {slot["starts_at"].replace("T", " ")}.')
            audit('booking.created', bid)
            db().commit()
            invalidate()
            return jsonify(id=bid), 201
        where, args = '', ()
        if g.user['role'] == 'student':
            where, args = ' WHERE b.student_id=?', (g.user['id'],)
        elif g.user['role'] == 'examiner':
            where, args = ' WHERE s.examiner_id=?', (g.user['id'],)
        result = rows(BOOKING_QUERY + where + ' ORDER BY s.starts_at DESC,b.id DESC', args)
        if g.user['role'] == 'student':
            for b in result:
                if not b['published']:
                    b['marks'] = b['remarks'] = b['scores'] = b['evaluation_status'] = None
        q = request.args.get('q', '').lower()
        return jsonify([r for r in result if q in f'{r["id"]} {r["student"]} {r["exam_name"]} {r["examiner"]}'.lower()])

    @scheduling.post('/api/bookings/<int:bid>/cancel')
    @auth('student', 'admin')
    def cancel(bid):
        db().execute('BEGIN IMMEDIATE')
        b = one(BOOKING_QUERY + ' WHERE b.id=?', (bid,))
        if g.user['role'] == 'student':
            if b['student_id'] != g.user['id']:
                fail('This booking belongs to another student.', 403)
            if now().isoformat() >= min(b['booking_end'], b['starts_at']):
                fail('Cancellation is closed because the booking deadline or slot start has passed.')
        if b['status'] != 'Booked' or b['evaluation_status'] is not None:
            fail('Only unevaluated active bookings can be cancelled.')
        db().execute("UPDATE bookings SET status='Cancelled',cancelled_at=? WHERE id=?", (now().isoformat(),bid))
        sync_slot(b['slot_id'])
        notify(b['student_id'], f'Booking cancelled: {b["exam_name"]}.')
        audit('booking.cancelled', bid)
        db().commit()
        invalidate()
        return jsonify(message='Booking cancelled.')

    @scheduling.post('/api/bookings/<int:bid>/move')
    @auth('admin')
    def move(bid):
        d = data('slot_id')
        db().execute('BEGIN IMMEDIATE')
        b = one(BOOKING_QUERY + ' WHERE b.id=?', (bid,))
        s = one(SLOT_QUERY + ' WHERE s.id=?', (d['slot_id'],))
        if b['status'] != 'Booked' or b['evaluation_status'] is not None or s['published'] or not s['examiner_active'] or s['exam_id'] != b['exam_id'] or s['available_seats'] <= 0 or s['status'] != 'Available' or s['starts_at'] <= now().isoformat():
            fail('Choose an available future slot for the same examination and an unevaluated active booking.')
        if rows("SELECT b.id FROM bookings b JOIN slots s ON s.id=b.slot_id WHERE b.student_id=? AND b.status!='Cancelled' AND b.id!=? AND s.starts_at<? AND s.ends_at>?", (b['student_id'], bid, s['ends_at'], s['starts_at'])):
            fail('The new slot overlaps the student schedule.')
        db().execute('UPDATE bookings SET slot_id=? WHERE id=?', (s['id'], bid))
        sync_slot(b['slot_id'])
        sync_slot(s['id'])
        notify(b['student_id'], f'Your booking for {b["exam_name"]} has been moved to {s["starts_at"]}, examiner: {s["examiner"]}.')
        for uid in {b['examiner_id'],s['examiner_id']}:
            notify(uid,f'Booking #{bid} for {b["student"]} was moved to {s["starts_at"]} with {s["examiner"]}.')
        audit('booking.moved', f'{bid}: {b["slot_id"]} -> {s["id"]}')
        db().execute("UPDATE audit SET entity_type='booking',entity_id=?,previous_values=?,updated_values=?,reason=? WHERE id=last_insert_rowid()",
                     (bid,json.dumps({'slot_id':b['slot_id'],'examiner_id':b['examiner_id']}),json.dumps({'slot_id':s['id'],'examiner_id':s['examiner_id']}),d.get('reason','')))
        db().commit()
        invalidate()
        return jsonify(message='Booking moved and student notified.')

    @scheduling.put('/api/bookings/<int:bid>/evaluation')
    @auth('examiner')
    def evaluate(bid):
        d = data('scores')
        db().execute('BEGIN IMMEDIATE')
        b = one(BOOKING_QUERY + ' WHERE b.id=?', (bid,))
        if b['examiner_id'] != g.user['id']:
            fail('You can evaluate only your booked students.', 403)
        if b['status'] == 'Cancelled' or b['published']:
            fail('Cancelled bookings and published results cannot be evaluated.')
        if now().isoformat() < b['starts_at']:
            fail('Evaluation opens when the examination slot starts.')
        criteria = rows('SELECT * FROM rubrics WHERE exam_id=?', (b['exam_id'],))
        if b['evaluation_status']=='Final':
            fail('A final evaluation already exists and is locked.',409)
        draft = d.get('draft') is True
        if not criteria or abs(sum(c['max_marks'] for c in criteria)-b['max_marks'])>.01 or abs(sum(c['weight'] for c in criteria) - 100) > .05:
            fail('The administrator must configure a complete rubric first.')
        expected = {str(c['id']) for c in criteria}
        if not isinstance(d['scores'], dict) or set(d['scores'])-expected or (not draft and set(d['scores'])!=expected):
            fail('Enter a score for every rubric criterion.')
        total = 0
        snapshot = []
        for c in criteria:
            key = str(c['id'])
            if draft and key not in d['scores']:
                continue
            score = number(d['scores'].get(key), c['name'])
            if score > c['max_marks']:
                fail(f'{c["name"]} exceeds its maximum marks.')
            comments = d.get('criterion_remarks',{})
            if not isinstance(comments,dict) or not isinstance(comments.get(key,''),str) or len(comments.get(key,''))>1000:
                fail('Criterion remarks must be text of up to 1,000 characters.')
            total += score
            snapshot.append(dict(id=c['id'],name=c['name'],score=score,maximum=c['max_marks'],weight=c['weight'],remarks=comments.get(key,'')))
        db().execute('INSERT INTO evaluations(booking_id,examiner_id,total,remarks,scores,evaluated_at,status) VALUES(?,?,?,?,?,?,?) ON CONFLICT(booking_id) DO UPDATE SET examiner_id=excluded.examiner_id,total=excluded.total,remarks=excluded.remarks,scores=excluded.scores,evaluated_at=excluded.evaluated_at,status=excluded.status',
                     (bid,g.user['id'],round(total,2),d.get('remarks',''),json.dumps(snapshot),now().isoformat(),'Draft' if draft else 'Final'))
        evaluation_id = one('SELECT id FROM evaluations WHERE booking_id=?',(bid,))['id']
        db().execute('DELETE FROM evaluation_scores WHERE evaluation_id=?',(evaluation_id,))
        db().executemany('INSERT INTO evaluation_scores VALUES(?,?,?,?)',
                         [(evaluation_id,c['id'],c['score'],c['remarks']) for c in snapshot])
        if not draft:
            db().execute("UPDATE bookings SET status='Completed' WHERE id=?", (bid,))
        audit('evaluation.draft' if draft else 'evaluation.saved', bid)
        db().commit()
        invalidate()
        return jsonify(message='Draft saved.' if draft else 'Final evaluation submitted.', total=round(total, 2))

    @scheduling.post('/api/slots/<int:sid>/complete')
    @auth('examiner')
    def complete(sid):
        db().execute('BEGIN IMMEDIATE')
        slot = one('SELECT * FROM slots WHERE id=? AND examiner_id=?', (sid, g.user['id']))
        if slot['starts_at'] > now().isoformat() or slot['status'] == 'Cancelled':
            fail('This slot cannot be completed yet.')
        if rows("SELECT id FROM bookings WHERE slot_id=? AND status='Booked'", (sid,)):
            fail('Evaluate all booked students before completing this slot.')
        db().execute("UPDATE slots SET status='Completed' WHERE id=?", (sid,))
        if not rows("SELECT id FROM slots WHERE exam_id=? AND status NOT IN ('Completed','Cancelled')", (slot['exam_id'],)):
            db().execute("UPDATE exams SET status='Completed' WHERE id=?", (slot['exam_id'],))
        audit('slot.completed', sid)
        db().commit()
        invalidate()
        return jsonify(message='Slot marked completed.')

    @academic.post('/api/exams/<int:eid>/publish')
    @auth('admin')
    def publish(eid):
        db().execute('BEGIN IMMEDIATE')
        exam = one('SELECT * FROM exams WHERE id=?', (eid,))
        if exam['published']:
            fail('Results have already been published.')
        if rows("SELECT id FROM bookings WHERE exam_id=? AND status='Booked'", (eid,)):
            fail('All active bookings must be evaluated before publication.')
        evaluated = rows("SELECT b.student_id FROM bookings b JOIN evaluations ev ON ev.booking_id=b.id WHERE b.exam_id=? AND ev.status='Final' AND b.status='Completed'", (eid,))
        if not evaluated:
            fail('There are no evaluations to publish.')
        db().execute("UPDATE exams SET published=1,published_at=?,status='Completed' WHERE id=?", (now().isoformat(),eid))
        for b in evaluated:
            from tasks import queue_mail
            import html
            recipient=one('SELECT email FROM users WHERE id=?',(b['student_id'],))['email']
            queue_mail(db(),f"result:{eid}:{b['student_id']}",'Result publication',recipient,'ExamHub results published',
                       '<p>Your scorecard for '+html.escape(exam['name'])+' is available in Results.</p>')
            notify(b['student_id'], f'Results published: {exam["name"]}. Open Results to view your marks and feedback.')
        audit('results.published', eid)
        db().commit()
        invalidate()
        return jsonify(message='Results published and students notified.')

    @operations.get('/api/dashboard')
    @auth()
    def dashboard():
        role, uid = g.user['role'], g.user['id']
        if role == 'admin':
            counts = cached('dashboard:institution',lambda:{t: one(f'SELECT COUNT(*) AS n FROM {t}')['n'] for t in ['courses','exams','slots','bookings']})
            counts.update({r + 's': one('SELECT COUNT(*) AS n FROM users WHERE role=?', (r,))['n'] for r in ['student', 'examiner']})
            counts.update(pending=one("SELECT COUNT(*) AS n FROM bookings WHERE status='Booked'")['n'],
                          results=one("SELECT COUNT(*) AS n FROM evaluations v JOIN bookings b ON b.id=v.booking_id JOIN exams e ON e.id=b.exam_id WHERE e.published AND v.status='Final'")['n'])
            activity = rows('SELECT a.*,u.name AS actor FROM audit a LEFT JOIN users u ON u.id=a.actor_id ORDER BY a.id DESC LIMIT 8')
        elif role == 'examiner':
            counts = dict(exams=one('SELECT COUNT(*) AS n FROM assignments WHERE examiner_id=?', (uid,))['n'],
                          slots=one("SELECT COUNT(*) AS n FROM slots WHERE examiner_id=? AND status!='Cancelled'", (uid,))['n'],
                          students=one("SELECT COUNT(*) AS n FROM bookings b JOIN slots s ON s.id=b.slot_id WHERE s.examiner_id=? AND b.status!='Cancelled'", (uid,))['n'],
                          pending=one("SELECT COUNT(*) AS n FROM bookings b JOIN slots s ON s.id=b.slot_id WHERE s.examiner_id=? AND b.status='Booked'", (uid,))['n'])
            activity = []
        else:
            counts = dict(exams=one("SELECT COUNT(*) AS n FROM exams e JOIN courses c ON c.id=e.course_id WHERE e.status='Booking Open' AND e.published=0 AND c.status='Active' AND e.booking_start<=? AND e.booking_end>?",(now().isoformat(),now().isoformat()))['n'],
                          bookings=one("SELECT COUNT(*) AS n FROM bookings WHERE student_id=? AND status='Booked'", (uid,))['n'],
                          completed=one("SELECT COUNT(*) AS n FROM bookings WHERE student_id=? AND status='Completed'", (uid,))['n'],
                          results=one('SELECT COUNT(*) AS n FROM evaluations ev JOIN bookings b ON b.id=ev.booking_id JOIN exams e ON e.id=b.exam_id WHERE b.student_id=? AND e.published=1', (uid,))['n'])
            activity = []
        return jsonify(counts=counts, activity=activity, date=now().isoformat(), timezone=os.getenv('EMP_TIMEZONE', 'Asia/Kolkata'))

    @operations.get('/api/reports')
    @auth('admin')
    def reports():
        return jsonify(monthly=rows('SELECT period,generated_at,delivery_status FROM monthly_reports ORDER BY period DESC'),statuses=rows('SELECT status,COUNT(*) AS count FROM exams GROUP BY status'),
                       workload=rows("SELECT u.name,COUNT(DISTINCT s.id) AS slots,COUNT(DISTINCT b.id) AS bookings,COUNT(ev.id) AS evaluated FROM users u LEFT JOIN slots s ON s.examiner_id=u.id LEFT JOIN bookings b ON b.slot_id=s.id AND b.status!='Cancelled' LEFT JOIN evaluations ev ON ev.booking_id=b.id AND ev.status='Final' WHERE u.role='examiner' GROUP BY u.id ORDER BY evaluated DESC"),
                       courses=rows('SELECT c.code,COUNT(DISTINCT e.id) AS exams,COUNT(DISTINCT b.id) AS bookings,ROUND(AVG(ev.total/e.max_marks*100),1) AS average FROM courses c LEFT JOIN exams e ON e.course_id=c.id LEFT JOIN bookings b ON b.exam_id=e.id LEFT JOIN evaluations ev ON ev.booking_id=b.id AND ev.status="Final" GROUP BY c.id'),
                       trends=rows("SELECT substr(created_at,1,7) AS month,COUNT(*) AS bookings FROM bookings GROUP BY month ORDER BY month"))

    @operations.get('/api/reports/monthly/<period>')
    @auth('admin')
    def report_preview(period):
        return jsonify(one('SELECT period,content,generated_at,delivery_status FROM monthly_reports WHERE period=?',(period,)))

    @operations.post('/api/reports/monthly')
    @auth('admin')
    def generate_report():
        from tasks import monthly_report
        try:
            job=monthly_report.delay()
        except Exception:
            fail('The monthly report could not be queued. Check the Redis service.',503)
        return jsonify(id=job.id,message='Monthly report queued.'),202

    @operations.get('/api/notifications')
    @auth()
    def notifications():
        return jsonify(rows('SELECT * FROM notifications WHERE user_id=? ORDER BY id DESC', (g.user['id'],)))

    @operations.patch('/api/notifications/read')
    @auth()
    def read_notifications():
        d = data()
        if 'id' in d:
            nid=number(d['id'],'Notification',1,True)
            one('SELECT id FROM notifications WHERE id=? AND user_id=?',(nid,g.user['id']))
            db().execute('UPDATE notifications SET read=1 WHERE id=? AND user_id=?',(nid,g.user['id']))
        else:
            db().execute('UPDATE notifications SET read=1 WHERE user_id=?',(g.user['id'],))
        return jsonify(message='Notifications updated.')

    @operations.post('/api/exports')
    @auth('student')
    def export():
        job_id = str(uuid.uuid4())
        db().execute("INSERT INTO jobs(id,user_id,status,created_at) VALUES(?,?,'Queued',?)", (job_id, g.user['id'], now().isoformat()))
        try:
            from tasks import export_history
            export_history.apply_async(args=[job_id], task_id=job_id)
        except Exception:
            db().execute("UPDATE jobs SET status='Failed',error='Redis or Celery is unavailable. Start the services and retry.' WHERE id=?", (job_id,))
            notify(g.user['id'],'Your CSV export could not be queued. Try again when the worker is available.')
            fail('Export could not be queued. Start Redis and the Celery worker, then retry.', 503)
        return jsonify(id=job_id, message='Export queued. You will receive a notification when it is ready.'), 202

    @operations.get('/api/exports')
    @auth('student')
    def export_list():
        return jsonify(rows('SELECT id,status,error,created_at,completed_at FROM jobs WHERE user_id=? ORDER BY created_at DESC', (g.user['id'],)))

    @operations.get('/api/exports/<job_id>/download')
    @auth('student')
    def download(job_id):
        job = one('SELECT * FROM jobs WHERE id=? AND user_id=?', (job_id, g.user['id']))
        if job['status'] != 'Completed':
            fail('The export is not ready.', 409)
        path = Path(app.config['INSTANCE']) / 'exports' / f'{job_id}.csv'
        if job['filename'] != path.name or not path.is_file():
            fail('The export file is no longer available.',404)
        return send_file(path, mimetype='text/csv', as_attachment=True, download_name='examination-history.csv')

    @app.cli.command('init-db')
    def init_command():
        initialize()
        print('Database initialized. One administrator exists.')

    @app.cli.command('seed-demo')
    def seed_command():
        initialize()
        seed()
        demo_examiners = rows("SELECT id FROM users WHERE email IN ('examiner@emp.local','arjun@emp.local') AND role='examiner'")
        if demo_examiners:
            current = now()
            for code, subject in [('CS2101','Operating Systems'),('CS2102','Computer Networks'),('CS2103','Software Engineering'),('CS2104','Web Development'),('CS2105','Cybersecurity Fundamentals')]:
                if rows('SELECT id FROM courses WHERE code=?', (code,)):
                    continue
                db().execute('BEGIN IMMEDIATE')
                cid = db().execute('INSERT INTO courses(code,name) VALUES(?,?)', (code,subject)).lastrowid
                dates = [current-timedelta(days=1), current+timedelta(days=5), current+timedelta(days=5), current+timedelta(days=10)]
                eid = db().execute("INSERT INTO exams(course_id,name,type,duration,max_marks,slot_start,slot_end,booking_start,booking_end,status) VALUES(?,?,'Practical',30,100,?,?,?,?,'Slot Creation')", (cid, subject+' Practical', *[d.isoformat() for d in dates])).lastrowid
                db().executemany('INSERT INTO assignments(exam_id,examiner_id) VALUES(?,?)', [(eid,e['id']) for e in demo_examiners])
                db().execute('INSERT INTO rubrics(exam_id,name,max_marks,weight) VALUES(?,?,?,?)', (eid,'Practical demonstration',100,100))
                db().commit()
            invalidate()
        print('Demo data ready. See README for login accounts.')

    def initialize():
        db().executescript((ROOT / 'schema.sql').read_text())
        migrate(db())
        if not rows("SELECT id FROM users WHERE role='admin'"):
            db().execute("INSERT INTO users(name,email,password,role,department) VALUES(?,?,?,'admin','Administration')", ('Portal Administrator', os.getenv('ADMIN_EMAIL', 'admin@emp.local'), generate_password_hash(os.getenv('ADMIN_PASSWORD', 'Admin@12345'))))

    def seed():
        if rows('SELECT id FROM courses'):
            return
        db().execute('BEGIN IMMEDIATE')
        ex = create_user(dict(name='Dr. Meera Sharma', email='examiner@emp.local', password='Examiner@123', department='Computer Science'), 'examiner')
        ex2 = create_user(dict(name='Prof. Arjun Rao', email='arjun@emp.local', password='Examiner@123', department='Computer Science'), 'examiner')
        st = create_user(dict(name='Aarav Patel', email='student@emp.local', password='Student@123', department='Computer Science'), 'student')
        st2 = create_user(dict(name='Ananya Singh', email='ananya@emp.local', password='Student@123', department='Computer Science'), 'student')
        for code, name in [('CS2001', 'Modern Application Development'), ('CS2002', 'Database Management Systems'), ('CS2003', 'Programming & Data Structures')]:
            db().execute('INSERT INTO courses(code,name,description) VALUES(?,?,?)', (code, name, 'Core undergraduate computer science course.'))
        current = now()
        specs = [('Application Development Viva', 1, 'Viva', 'Booking Open', 3), ('Database Design Practical', 2, 'Practical', 'Slot Creation', 8), ('Capstone Project Review', 1, 'Project Demo', 'Draft', 14), ('Data Structures Assessment', 3, 'Assessment', 'Completed', -3)]
        for name, cid, typ, status, day in specs:
            if status == 'Slot Creation':
                times = [current-timedelta(days=2), current+timedelta(days=2), current+timedelta(days=3), current+timedelta(days=5)]
            elif status == 'Draft':
                times = [current+timedelta(days=1), current+timedelta(days=3), current+timedelta(days=4), current+timedelta(days=7)]
            elif status == 'Completed':
                times = [current-timedelta(days=14), current-timedelta(days=12), current-timedelta(days=11), current-timedelta(days=5)]
            else:
                times = [current-timedelta(days=7), current-timedelta(days=3), current-timedelta(days=2), current+timedelta(days=2)]
            eid = db().execute('INSERT INTO exams(course_id,name,type,duration,max_marks,slot_start,slot_end,booking_start,booking_end,status,instructions,published) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)', (cid, name, typ, 30, 100, *[t.isoformat() for t in times], status, 'Bring your student ID. Join 10 minutes early and keep your project ready.', int(status=='Completed'))).lastrowid
            db().executemany('INSERT INTO assignments(exam_id,examiner_id) VALUES(?,?)', [(eid, ex), (eid, ex2)])
            db().executemany('INSERT INTO rubrics(exam_id,name,max_marks,weight,description) VALUES(?,?,?,?,?)', [(eid, 'Conceptual understanding', 40, 40, 'Explain the underlying concepts clearly.'), (eid, 'Implementation', 40, 40, 'Demonstrate a working and correct solution.'), (eid, 'Communication', 20, 20, 'Present and respond to questions effectively.')])
            if status in ('Booking Open', 'Completed'):
                for index, examiner in enumerate([ex, ex2]):
                    start = (current + timedelta(days=day)).replace(hour=10+index, minute=0, second=0)
                    sid = db().execute('INSERT INTO slots(exam_id,examiner_id,starts_at,ends_at,capacity,location,status) VALUES(?,?,?,?,?,?,?)', (eid, examiner, start.isoformat(), (start+timedelta(minutes=60)).isoformat(), 4, f'Lab {index+1}, Academic Block', 'Completed' if status=='Completed' else 'Available')).lastrowid
                    if index == 0:
                        bid = db().execute('INSERT INTO bookings(student_id,slot_id,exam_id,status) VALUES(?,?,?,?)', (st, sid, eid, 'Completed' if status=='Completed' else 'Booked')).lastrowid
                        if status == 'Completed':
                            scores = [dict(name=n, score=s, maximum=w, weight=w) for n,s,w in [('Conceptual understanding',36,40),('Implementation',32,40),('Communication',18,20)]]
                            db().execute('INSERT INTO evaluations(booking_id,examiner_id,total,remarks,scores,evaluated_at) VALUES(?,?,?,?,?,?)', (bid, ex, 86, 'Strong understanding and a clear explanation. Add more edge case tests to strengthen your implementation.', json.dumps(scores), start.isoformat()))
        db().execute('INSERT INTO notifications(user_id,message) VALUES(?,?)', (st, 'Welcome to EMP. Your Data Structures result is ready to view.'))
        db().commit()
        invalidate()

    requests_api = change_request_routes(db, auth, data, number, fail, now)
    for routes in (public, academic, scheduling, operations, requests_api):
        app.register_blueprint(routes)

    app.emp_db = db
    app.emp_initialize = initialize
    app.emp_seed = seed
    app.emp_cache_prefix = prefix
    return app


if __name__ == '__main__':
    application = create_app()
    with application.app_context():
        application.emp_initialize()
    application.run(host='127.0.0.1', port=int(os.getenv('PORT', '5000')), debug=False)
