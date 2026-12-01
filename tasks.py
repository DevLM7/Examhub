"""Run: celery -A tasks.celery worker --pool=solo --loglevel=info
Separate scheduler: celery -A tasks.celery beat --loglevel=info
"""
import csv
import html
import json
import os
import smtplib
import sqlite3
from datetime import datetime, timedelta
from email.message import EmailMessage
from pathlib import Path

from celery import Celery
from celery.schedules import crontab
from app import ROOT, now

INSTANCE = Path(os.getenv('EMP_INSTANCE', str(ROOT / 'instance')))
celery = Celery('emp', broker=os.getenv('REDIS_URL', 'redis://127.0.0.1:6379/0'),
                backend=os.getenv('REDIS_URL', 'redis://127.0.0.1:6379/0'))
celery.conf.update(timezone=os.getenv('EMP_TIMEZONE', 'Asia/Kolkata'), enable_utc=True,
                   broker_connection_retry_on_startup=True, broker_connection_timeout=2,
                   task_publish_retry=False,
                   beat_schedule={
                       'pending-mail': {'task':'emp.dispatch_mail','schedule':60.0},
                       'daily-examination-reminders': {'task': 'emp.daily_reminders', 'schedule': crontab(hour=int(os.getenv('EMP_REMINDER_HOUR','8')), minute=0)},
                       'monthly-admin-report': {'task': 'emp.monthly_report', 'schedule': crontab(day_of_month=1, hour=int(os.getenv('EMP_REPORT_HOUR','7')), minute=0)}
                   })


def connect():
    db = sqlite3.connect(INSTANCE / 'emp.sqlite3', timeout=30)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys=ON')
    return db


def deliver(to, subject, body):
    message = EmailMessage()
    message['From'] = os.getenv('MAIL_FROM', 'examinations@emp.local')
    message['To'] = to
    message['Subject'] = subject
    message.set_content('Open the HTML version to read this examination notification.')
    message.add_alternative(body, subtype='html')
    host = os.getenv('SMTP_HOST')
    if host:
        with smtplib.SMTP(host, int(os.getenv('SMTP_PORT', '1025')), timeout=15) as smtp:
            if os.getenv('SMTP_TLS') == '1':
                smtp.starttls()
            if os.getenv('SMTP_USER'):
                smtp.login(os.environ['SMTP_USER'], os.environ['SMTP_PASSWORD'])
            smtp.send_message(message)
    else:
        # Local delivery sink lets the entire demo run without an email account.
        outbox = INSTANCE / 'outbox'
        outbox.mkdir(parents=True, exist_ok=True)
        import uuid
        (outbox / f'{now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex}.eml').write_bytes(message.as_bytes())


def queue_mail(db, key, kind, recipient, subject, body):
    return db.execute("INSERT OR IGNORE INTO delivery_logs(delivery_key,kind,recipient,subject,body,updated_at) VALUES(?,?,?,?,?,?)",
                      (key,kind,recipient,subject,body,now().isoformat())).rowcount


def send_pending(db, key):
    current=now()
    claimed=db.execute("""UPDATE delivery_logs SET status='Sending',attempts=attempts+1,updated_at=?
                          WHERE delivery_key=? AND attempts<5 AND
                          (status IN ('Pending','Failed') OR (status='Sending' AND updated_at<?))""",
                       (current.isoformat(),key,(current-timedelta(minutes=10)).isoformat())).rowcount
    db.commit()
    if not claimed:
        return
    row=db.execute('SELECT * FROM delivery_logs WHERE delivery_key=?',(key,)).fetchone()
    try:
        deliver(row['recipient'],row['subject'],row['body'])
        state,error=('Sent' if os.getenv('SMTP_HOST') else 'Captured locally'),None
    except (OSError,smtplib.SMTPException) as exc:
        state,error='Failed',type(exc).__name__
    db.execute('UPDATE delivery_logs SET status=?,error=?,updated_at=? WHERE delivery_key=?',(state,error,now().isoformat(),key))
    if row['kind']=='Monthly report':
        db.execute('UPDATE monthly_reports SET delivery_status=? WHERE period=?',(state,key.split(':')[1]))
    db.commit()


@celery.task(name='emp.dispatch_mail')
def dispatch_mail():
    db=connect()
    try:
        for row in db.execute("SELECT delivery_key FROM delivery_logs WHERE status IN ('Pending','Failed','Sending') AND attempts<5 ORDER BY updated_at LIMIT 100").fetchall():
            send_pending(db,row['delivery_key'])
    finally:
        db.close()


def csv_cell(value):
    text = '' if value is None else str(value)
    return "'" + text if text.startswith(('=', '+', '-', '@', '\t', '\r')) else text


@celery.task(name='emp.export_history',autoretry_for=(sqlite3.OperationalError,),retry_backoff=True,max_retries=3)
def export_history(job_id):
    db = connect()
    job=None
    try:
        db.execute("BEGIN IMMEDIATE")
        job = db.execute('SELECT * FROM jobs WHERE id=?', (job_id,)).fetchone()
        if not job:
            return
        if job['status']=='Completed':
            return job['filename']
        db.execute("UPDATE jobs SET status='Processing' WHERE id=?", (job_id,))
        db.commit()
        db.execute("BEGIN IMMEDIATE")
        latest=db.execute('SELECT status,filename FROM jobs WHERE id=?',(job_id,)).fetchone()
        if latest['status']=='Completed':
            return latest['filename']
        records = db.execute('''SELECT b.student_id,e.name,c.name AS course,s.starts_at,u.name AS examiner,
                                     CASE WHEN e.published THEN ev.total ELSE NULL END AS marks,b.status
                               FROM bookings b JOIN slots s ON s.id=b.slot_id JOIN exams e ON e.id=b.exam_id
                               JOIN courses c ON c.id=e.course_id JOIN users u ON u.id=s.examiner_id
                               LEFT JOIN evaluations ev ON ev.booking_id=b.id WHERE b.student_id=? ORDER BY s.starts_at''', (job['user_id'],)).fetchall()
        directory = INSTANCE / 'exports'
        directory.mkdir(parents=True, exist_ok=True)
        filename = f'{job_id}.csv'
        pending_file=directory / (filename+'.tmp')
        with pending_file.open('w', newline='', encoding='utf-8-sig') as handle:
            writer = csv.writer(handle)
            writer.writerow(['Student ID', 'Examination Name', 'Course', 'Examination Date', 'Examiner', 'Marks Obtained', 'Booking Status'])
            writer.writerows([[csv_cell(v) for v in row] for row in records])
        pending_file.replace(directory / filename)
        db.execute("UPDATE jobs SET status='Completed',filename=?,error=NULL,completed_at=? WHERE id=?", (filename,now().isoformat(),job_id))
        db.execute('INSERT INTO notifications(user_id,message,created_at) VALUES(?,?,?)', (job['user_id'], 'Your examination history export is ready. Open History to download your CSV.', now().isoformat()))
        db.commit()
        return filename
    except Exception as exc:
        db.rollback()
        db.execute("UPDATE jobs SET status='Failed',error=? WHERE id=?", (type(exc).__name__, job_id))
        if job:
            db.execute('INSERT INTO notifications(user_id,message,created_at) VALUES(?,?,?)',(job['user_id'],'Your CSV export failed. You can request another export in History.',now().isoformat()))
        db.commit()
        raise
    finally:
        db.close()


@celery.task(name='emp.daily_reminders')
def daily_reminders():
    current = now()
    tomorrow = current + timedelta(days=1)
    db = connect()
    try:
        records = db.execute('''SELECT b.id,b.student_id,st.name AS student,st.email,c.name AS course,s.location,s.meeting_link,e.name,e.instructions,s.starts_at,s.ends_at,u.name AS examiner
                                FROM bookings b JOIN slots s ON s.id=b.slot_id JOIN exams e ON e.id=b.exam_id
                                JOIN courses c ON c.id=e.course_id JOIN users st ON st.id=b.student_id JOIN users u ON u.id=s.examiner_id
                                WHERE b.status='Booked' AND s.starts_at>=? AND s.starts_at<?''', (current.isoformat(), tomorrow.isoformat())).fetchall()
        for r in records:
            body = '<h1>Upcoming examination</h1>' + ''.join(f'<p><b>{label}:</b> {html.escape(r[key] or "—")}</p>' for label,key in [('Student','student'),('Course','course'),('Venue','location'),('Meeting','meeting_link'),('Examination','name'),('Date and time','starts_at'),('End time','ends_at'),('Examiner','examiner'),('Instructions','instructions')])
            key=f"reminder:{r['id']}:{r['starts_at']}"
            if queue_mail(db,key,'Reminder',r['email'],f'Reminder: {r["name"]}',body):
                db.execute('INSERT INTO notifications(user_id,message,created_at) VALUES(?,?,?)', (r['student_id'], f'Reminder: {r["name"]} at {r["starts_at"]}, examiner {r["examiner"]}. {r["instructions"]}', current.isoformat()))
            db.commit()
            send_pending(db,key)
        return len(records)
    finally:
        db.close()


@celery.task(name='emp.monthly_report')
def monthly_report():
    end = now().replace(day=1, hour=0, minute=0, second=0)
    start = (end-timedelta(days=1)).replace(day=1)
    db = connect()
    try:
        dates = (start.isoformat(), end.isoformat())
        conducted = db.execute("SELECT COUNT(DISTINCT exam_id) FROM slots WHERE status='Completed' AND starts_at>=? AND starts_at<?", dates).fetchone()[0]
        evaluated = db.execute('SELECT COUNT(DISTINCT b.student_id) FROM evaluations ev JOIN bookings b ON b.id=ev.booking_id JOIN slots s ON s.id=b.slot_id WHERE ev.status="Final" AND s.starts_at>=? AND s.starts_at<?', dates).fetchone()[0]
        completed = db.execute("SELECT COUNT(*) FROM bookings b JOIN slots s ON s.id=b.slot_id WHERE b.status='Completed' AND s.starts_at>=? AND s.starts_at<?", dates).fetchone()[0]
        pending = db.execute("SELECT COUNT(*) FROM bookings b JOIN slots s ON s.id=b.slot_id WHERE b.status='Booked' AND s.starts_at>=? AND s.starts_at<?", dates).fetchone()[0]
        workload = db.execute('SELECT u.name,COUNT(ev.id) AS count FROM evaluations ev JOIN users u ON u.id=ev.examiner_id JOIN bookings b ON b.id=ev.booking_id JOIN slots s ON s.id=b.slot_id WHERE ev.status="Final" AND s.starts_at>=? AND s.starts_at<? GROUP BY u.id ORDER BY count DESC', dates).fetchall()
        body = f'<h1>Monthly examination report</h1><p>{start:%B %Y}</p><table cellpadding="10"><tr><th>Examinations conducted</th><td>{conducted}</td></tr><tr><th>Students evaluated</th><td>{evaluated}</td></tr><tr><th>Completed bookings</th><td>{completed}</td></tr><tr><th>Pending evaluations</th><td>{pending}</td></tr></table><h2>Most active examiners</h2><ul>'
        body += ''.join(f'<li>{html.escape(r["name"])}: {r["count"]} evaluations</li>' for r in workload) + '</ul>'
        capacity=db.execute("SELECT COALESCE(SUM(capacity),0) FROM slots WHERE status!='Cancelled' AND starts_at>=? AND starts_at<?",dates).fetchone()[0]
        reserved=completed+pending
        body='<main style="max-width:720px;margin:auto;font:16px Arial;color:#172340"><header style="padding:20px;background:#152039;color:white">ExamHub · Examinations, simplified.</header>'+body
        body+=f'<h2>Session utilisation</h2><p>{reserved} reserved seats out of {capacity} offered. Cancelled sessions and reservations are excluded.</p><p>Conducted examinations have at least one completed session. Student counts use distinct students with final evaluations. All metrics use session start dates in the reporting month.</p></main>'
        admin = db.execute("SELECT email FROM users WHERE role='admin'").fetchone()
        period=start.strftime('%Y-%m')
        key='report:'+period
        db.execute('INSERT OR IGNORE INTO monthly_reports(period,content,generated_at) VALUES(?,?,?)',(period,body,now().isoformat()))
        queue_mail(db,key,'Monthly report',admin['email'],f'Examination report {period}',body)
        db.commit()
        report_dir = INSTANCE / 'reports'
        report_dir.mkdir(parents=True, exist_ok=True)
        (report_dir / f'{start:%Y-%m}.html').write_text(body, encoding='utf8')
        send_pending(db,key)
        return {'conducted': conducted, 'evaluated': evaluated, 'completed': completed, 'pending': pending}
    finally:
        db.close()
