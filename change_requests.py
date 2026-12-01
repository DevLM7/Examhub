"""Booking and slot conversations. Access follows the current schedule assignment."""
from flask import Blueprint, g, jsonify, request


SUMMARY = """
    SELECT dest.role AS recipient_role,dest.name AS recipient_name,r.recipient_id,r.id,r.booking_id,r.slot_id,r.subject,r.status,r.created_at,r.updated_at,
           r.requester_id,creator.name AS requester,creator.role AS requester_role,
           e.name AS exam_name,s.starts_at,s.examiner_id,b.student_id,
           examiner.name AS examiner,student.name AS student,
           (SELECT COUNT(*) FROM change_request_messages m WHERE m.request_id=r.id) AS message_count
    FROM change_requests r
    LEFT JOIN users dest ON dest.id=r.recipient_id
    JOIN users creator ON creator.id=r.requester_id
    LEFT JOIN bookings b ON b.id=r.booking_id
    JOIN slots s ON s.id=COALESCE(b.slot_id,r.slot_id)
    JOIN exams e ON e.id=s.exam_id
    JOIN users examiner ON examiner.id=s.examiner_id
    LEFT JOIN users student ON student.id=b.student_id
"""


def change_request_routes(db, auth, data, number, fail, now):
    routes = Blueprint('change_requests', __name__, url_prefix='/api/change-requests')

    def visible_threads(request_id=None):
        scope, args = '1=1', []
        if g.user['role'] == 'student':
            scope, args = 'b.student_id=?', [g.user['id']]
        elif g.user['role'] == 'examiner':
            scope, args = 's.examiner_id=?', [g.user['id']]
        scope += ' AND (r.recipient_id IS NULL OR r.requester_id=? OR r.recipient_id=?)'
        args.extend([g.user['id'],g.user['id']])
        if request_id is not None:
            scope += ' AND r.id=?'
            args.append(request_id)
        return db().execute(SUMMARY + ' WHERE ' + scope + ' ORDER BY r.updated_at DESC,r.id DESC', args)

    def thread(request_id):
        row = visible_threads(request_id).fetchone()
        if row is None:
            fail('Change request not found.', 404)
        return dict(row)

    def checked_text(payload, key, limit):
        value = payload.get(key)
        if not isinstance(value, str) or not value.strip() or len(value.strip()) > limit:
            fail(f'Enter a {key} of 1 to {limit} characters.')
        return value.strip()

    def add_message(item, body, timestamp, event):
        row = db().execute('INSERT INTO change_request_messages(request_id,author_id,body,created_at) VALUES(?,?,?,?)',
                           (item['id'],g.user['id'],body,timestamp))
        recipients = db().execute("""SELECT id FROM users WHERE active=1 AND id!=?
                                     AND (role='admin' OR id=? OR id=?) AND (? IS NULL OR id=? OR id=?)""",
                                  (g.user['id'],item['examiner_id'],item['student_id'],item['recipient_id'],item['recipient_id'],item['requester_id'])).fetchall()
        title = f"Change request #{item['id']}"
        db().executemany("""INSERT INTO notifications(user_id,type,title,message,entity_id,created_at)
                            VALUES(?,'Change request',?,?,?,?)""",
                         [(u['id'],title,f"{title} {event} · {item['subject']}",item['id'],timestamp)
                          for u in recipients])
        return row.lastrowid

    @routes.route('', methods=['GET','POST'])
    @auth()
    def collection():
        if request.method == 'GET':
            return jsonify([dict(r) for r in visible_threads()])
        payload = data('subject','message')
        subject = checked_text(payload,'subject',120)
        message = checked_text(payload,'message',2000)
        if ('booking_id' in payload) == ('slot_id' in payload):
            fail('Choose exactly one booking or slot for this request.')
        booking_id = slot_id = None
        db().execute('BEGIN IMMEDIATE')
        if 'booking_id' in payload:
            booking_id = number(payload['booking_id'],'Booking ID',1,True)
            target = db().execute("""SELECT b.student_id,s.examiner_id FROM bookings b
                                     JOIN slots s ON s.id=b.slot_id WHERE b.id=?""",(booking_id,)).fetchone()
        else:
            if g.user['role'] == 'student':
                fail('Choose one of your bookings to contact its examiner and administrator.',403)
            slot_id = payload['slot_id']
            target = db().execute('SELECT NULL AS student_id,examiner_id FROM slots WHERE id=?',(slot_id,)).fetchone()
        role = g.user['role']
        if target is None or (role != 'admin' and target[role+'_id'] != g.user['id']):
            fail('Booking or slot not found.',404)
        destination = payload.get('recipient_role','shared')
        recipient_id = None
        if destination != 'shared':
            if destination not in ('student','examiner','admin') or destination == role:
                fail('Choose a recipient from the roles available for this record.')
            if destination == 'admin':
                recipient = db().execute("SELECT id FROM users WHERE role='admin' AND active=1").fetchone()
            else:
                recipient = db().execute('SELECT id FROM users WHERE id=? AND role=? AND active=1',
                                         (target[destination+'_id'],destination)).fetchone()
            if not recipient:
                fail('No active recipient in that role is linked to this record.')
            recipient_id = recipient['id']
        timestamp = now().isoformat()
        row = db().execute("""INSERT INTO change_requests(booking_id,slot_id,requester_id,subject,created_at,updated_at,recipient_id)
                              VALUES(?,?,?,?,?,?,?)""",(booking_id,slot_id,g.user['id'],subject,timestamp,timestamp,recipient_id))
        request_id = row.lastrowid
        add_message(thread(request_id),message,timestamp,'opened')
        db().commit()
        return jsonify(id=request_id),201

    @routes.get('/<int:request_id>')
    @auth()
    def detail(request_id):
        db().execute('BEGIN')
        item = thread(request_id)
        item['messages'] = [dict(r) for r in db().execute("""
            SELECT m.id,u.name AS author,u.role,m.body,m.created_at FROM change_request_messages m
            JOIN users u ON u.id=m.author_id WHERE m.request_id=? ORDER BY m.id""",(request_id,))]
        db().commit()
        return jsonify(item)

    @routes.post('/<int:request_id>/messages')
    @auth()
    def reply(request_id):
        body = checked_text(data('message'),'message',2000)
        db().execute('BEGIN IMMEDIATE')
        item = thread(request_id)
        if item['status'] != 'Open':
            fail('This request has already been resolved.',409)
        timestamp = now().isoformat()
        message_id = add_message(item,body,timestamp,'received a reply')
        db().execute('UPDATE change_requests SET updated_at=? WHERE id=?',(timestamp,request_id))
        db().commit()
        return jsonify(id=message_id),201

    @routes.post('/<int:request_id>/decision')
    @auth('admin')
    def decision(request_id):
        payload = data('message','status')
        body = checked_text(payload,'message',2000)
        status = payload['status']
        if status not in ('Approved','Declined'):
            fail('Choose Approved or Declined.')
        db().execute('BEGIN IMMEDIATE')
        item = thread(request_id)
        if item['status'] != 'Open':
            fail('This request has already been resolved.',409)
        timestamp = now().isoformat()
        db().execute('UPDATE change_requests SET status=?,updated_at=? WHERE id=?',(status,timestamp,request_id))
        add_message(item,body,timestamp,f'was {status.lower()}')
        db().execute("""INSERT INTO audit(actor_id,action,detail,created_at,entity_type,entity_id,reason)
                        VALUES(?,?,?,?,?,?,?)""",
                     (g.user['id'],'change_request.'+status.lower(),str(request_id),timestamp,
                      'change_request',request_id,body))
        db().commit()
        return jsonify(id=request_id,status=status)

    return routes
