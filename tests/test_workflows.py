"""Standard-library tests; each test uses an isolated, programmatically created SQLite database."""
import json
import os
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import create_app, now


class PortalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.instance = Path(self.temp.name)
        self.app = create_app({'TESTING': True, 'DATABASE': str(self.instance/'emp.sqlite3'), 'INSTANCE': str(self.instance), 'SECRET_KEY': 'test-secret-long-enough-for-hs256-signing'})
        self.client = self.app.test_client()
        with self.app.app_context():
            self.app.emp_initialize()
            self.app.emp_seed()
        self.admin = self.login('admin', 'Admin@12345')
        self.examiner = self.login('examiner', 'Examiner@123')
        self.student = self.login('student', 'Student@123')
        self.other = self.login('ananya', 'Student@123')

    def tearDown(self):
        self.temp.cleanup()

    def login(self, name, password):
        r = self.client.post('/api/login', json={'email': name+'@emp.local', 'password': password})
        self.assertEqual(r.status_code, 200)
        return {'Authorization': 'Bearer '+r.json['token']}

    def sql(self, statement, values=()):
        with self.app.app_context():
            db = self.app.emp_db()
            result = db.execute(statement, values)
            return [dict(r) for r in result.fetchall()]

    def test_authentication_and_single_admin(self):
        self.assertEqual(self.client.get('/api/dashboard').status_code, 401)
        self.assertEqual(self.client.post('/api/login', json={'email':'student@emp.local','password':'wrong'}).status_code, 401)
        r = self.client.post('/api/register', json={'name':'New Student','email':'new@example.com','password':'Student@123','role':'admin'})
        self.assertEqual(r.status_code, 201)
        self.assertEqual(self.sql("SELECT role FROM users WHERE email='new@example.com'")[0]['role'], 'student')
        with self.app.app_context():
            self.app.emp_initialize()
        self.assertEqual(len(self.sql("SELECT id FROM users WHERE role='admin'")), 1)

    def test_role_access(self):
        self.assertEqual(self.client.get('/api/users', headers=self.student).status_code, 403)
        self.assertEqual(self.client.post('/api/courses', headers=self.examiner, json={'name':'x','code':'x'}).status_code, 403)
        self.assertEqual(self.client.get('/api/reports', headers=self.examiner).status_code, 403)
        exams = self.client.get('/api/exams', headers=self.student).json
        self.assertFalse(any(e['status']=='Draft' for e in exams))

    def test_profile_validation_is_atomic(self):
        self.assertEqual(self.client.put('/api/me', headers=self.student, json={'name':'Changed','password':'short'}).status_code, 400)
        self.assertEqual(self.client.get('/api/me', headers=self.student).json['name'], 'Aarav Patel')

    def test_course_crud_and_history_protection(self):
        r = self.client.post('/api/courses', headers=self.admin, json={'code':'TEST101','name':'Test course'})
        cid = r.json['id']
        self.assertEqual(r.status_code, 201)
        self.assertEqual(self.client.put(f'/api/courses/{cid}', headers=self.admin, json={'code':'TEST102','name':'Updated','status':'Inactive'}).status_code, 200)
        self.assertEqual(self.client.delete(f'/api/courses/{cid}', headers=self.admin).status_code, 200)
        self.assertEqual(self.client.delete('/api/courses/1', headers=self.admin).status_code, 409)

    def test_booking_duplicate_cancel_and_rebook(self):
        r = self.client.post('/api/bookings', headers=self.other, json={'slot_id':1})
        self.assertEqual(r.status_code, 201, r.json)
        bid = r.json['id']
        self.assertEqual(self.client.post('/api/bookings', headers=self.other, json={'slot_id':2}).status_code, 409)
        self.assertEqual(self.client.post(f'/api/bookings/{bid}/cancel', headers=self.student, json={}).status_code, 403)
        self.assertEqual(self.client.post(f'/api/bookings/{bid}/cancel', headers=self.other, json={}).status_code, 200)
        self.assertEqual(self.client.post('/api/bookings', headers=self.other, json={'slot_id':2}).status_code, 201)

    def test_capacity_and_concurrent_requests(self):
        self.sql('UPDATE slots SET capacity=2 WHERE id=1')
        self.assertEqual(self.client.post('/api/register',json={'name':'Third Student','email':'third@emp.local','password':'Student@123'}).status_code,201)
        third = self.login('third','Student@123')
        def reserve(headers):
            c = self.app.test_client()
            return c.post('/api/bookings', headers=headers, json={'slot_id':1}).status_code
        with ThreadPoolExecutor(max_workers=2) as pool:
            result = list(pool.map(reserve, [self.other,third]))
        self.assertEqual(sorted(result), [201, 409])
        self.assertEqual(self.sql('SELECT status FROM slots WHERE id=1')[0]['status'], 'Full')
        active = self.sql("SELECT COUNT(*) AS n FROM bookings WHERE slot_id=1 AND status!='Cancelled'")[0]['n']
        self.assertEqual(active, 2)

    def test_booking_window_enforced(self):
        self.sql("UPDATE exams SET booking_end=? WHERE id=1", ((now()-timedelta(hours=1)).isoformat(),))
        r = self.client.post('/api/bookings', headers=self.other, json={'slot_id':1})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.client.post('/api/bookings/1/cancel', headers=self.student, json={}).status_code, 400)

    def test_student_overlap_blocked(self):
        self.sql('UPDATE slots SET starts_at=(SELECT starts_at FROM slots WHERE id=1), ends_at=(SELECT ends_at FROM slots WHERE id=1) WHERE id=3')
        self.sql("UPDATE exams SET published=0,status='Booking Open',booking_start=?,booking_end=? WHERE id=4", ((now()-timedelta(days=1)).isoformat(),(now()+timedelta(days=1)).isoformat()))
        self.sql("UPDATE slots SET status='Available' WHERE id=3")
        self.assertEqual(self.client.post('/api/bookings', headers=self.student, json={'slot_id':3}).status_code,409)

    def test_slot_creation_window_assignment_and_overlap(self):
        start = (now()+timedelta(days=8)).replace(hour=10,minute=0,second=0)
        d = dict(exam_id=2,starts_at=start.isoformat(),ends_at=(start+timedelta(hours=1)).isoformat(),capacity=2)
        r = self.client.post('/api/slots', headers=self.examiner, json=d)
        self.assertEqual(r.status_code, 200, r.json)
        self.assertEqual(self.client.post('/api/slots', headers=self.examiner, json=d).status_code,409)
        d['exam_id']=1
        self.assertEqual(self.client.post('/api/slots', headers=self.examiner, json=d).status_code,400)
        self.assertEqual(self.client.delete('/api/slots/2', headers=self.examiner).status_code,403)

    def test_admin_move_and_reassign(self):
        self.assertEqual(self.client.post('/api/bookings/1/move', headers=self.admin, json={'slot_id':2}).status_code, 200)
        self.assertEqual(self.sql('SELECT slot_id FROM bookings WHERE id=1')[0]['slot_id'],2)
        self.assertTrue(self.sql('SELECT * FROM notifications WHERE message LIKE ?', ('%moved%',)))
        slot = self.sql('SELECT * FROM slots WHERE id=2')[0]
        slot['examiner_id']=2
        slot['starts_at']=(now()+timedelta(days=4)).isoformat()
        slot['ends_at']=(now()+timedelta(days=4,hours=1)).isoformat()
        self.assertEqual(self.client.put('/api/slots/2', headers=self.admin,json=slot).status_code,200)

    def test_evaluate_publish_and_result_privacy(self):
        self.sql('UPDATE slots SET starts_at=?,ends_at=? WHERE id=1', ((now()-timedelta(hours=1)).isoformat(),now().isoformat()))
        criteria = self.sql('SELECT * FROM rubrics WHERE exam_id=1')
        scores = {str(c['id']):c['max_marks']*.8 for c in criteria}
        r = self.client.put('/api/bookings/1/evaluation',headers=self.examiner,json={'scores':scores,'remarks':'Good work'})
        self.assertEqual(r.status_code,200,r.json)
        self.assertEqual(r.json['total'],80)
        bookings = self.client.get('/api/bookings',headers=self.student).json
        self.assertIsNone(next(b for b in bookings if b['id']==1)['marks'])
        self.assertEqual(self.client.post('/api/slots/1/complete',headers=self.examiner,json={}).status_code,200)
        self.assertEqual(self.client.post('/api/exams/1/publish',headers=self.admin,json={}).status_code,200)
        bookings = self.client.get('/api/bookings',headers=self.student).json
        self.assertEqual(next(b for b in bookings if b['id']==1)['marks'],80)
        self.assertEqual(self.client.put('/api/bookings/1/evaluation',headers=self.examiner,json={'scores':scores}).status_code,400)

    def test_rubric_and_score_validation(self):
        self.assertEqual(self.client.put('/api/exams/1/rubrics',headers=self.admin,json={'criteria':[{'name':'Only','max_marks':10,'weight':50}]}).status_code,400)
        self.assertEqual(self.client.put('/api/exams/4/rubrics',headers=self.admin,json={'criteria':[{'name':'Only','max_marks':10,'weight':100}]}).status_code,400)
        self.assertEqual(self.client.put('/api/bookings/1/evaluation',headers=self.examiner,json={'scores':{}}).status_code,400)
        self.assertEqual(self.client.post('/api/exams/1/publish',headers=self.admin,json={}).status_code,400)
        self.sql('UPDATE slots SET starts_at=? WHERE id=1',((now()-timedelta(hours=1)).isoformat(),))
        criteria = self.sql('SELECT id FROM rubrics WHERE exam_id=1')
        scores = {str(c['id']):101 for c in criteria}
        self.assertEqual(self.client.put('/api/bookings/1/evaluation',headers=self.examiner,json={'scores':scores}).status_code,400)
        self.assertEqual(self.client.put('/api/bookings/1/evaluation',headers=self.examiner,json={'scores':{}}).status_code,400)
        arjun=self.login('arjun','Examiner@123')
        self.assertEqual(self.client.put('/api/bookings/1/evaluation',headers=arjun,json={'scores':scores}).status_code,403)

    def test_tasks_export_reminder_and_monthly_report(self):
        import tasks
        with patch.object(tasks,'INSTANCE',self.instance), patch.dict(os.environ,{'SMTP_HOST':''}):
            uid = self.sql("SELECT id FROM users WHERE email='student@emp.local'")[0]['id']
            self.sql("INSERT INTO jobs(id,user_id,status) VALUES('test-export',?,'Pending')",(uid,))
            filename = tasks.export_history.run('test-export')
            self.assertTrue((self.instance/'exports'/filename).exists())
            text = (self.instance/'exports'/filename).read_text(encoding='utf-8-sig')
            self.assertIn('Student ID,Examination Name,Course',text)
            self.assertIn('86.0',text)
            self.assertEqual(self.client.get('/api/exports/test-export/download',headers=self.other).status_code,404)
            with self.client.get('/api/exports/test-export/download',headers=self.student) as download:
                self.assertEqual(download.status_code,200)
            self.sql('UPDATE slots SET starts_at=? WHERE id=1',((now()+timedelta(hours=3)).isoformat(),))
            self.assertEqual(tasks.daily_reminders.run(),1)
            report = tasks.monthly_report.run()
            self.assertIn('pending',report)
            self.assertEqual(len(list((self.instance/'outbox').glob('*.eml'))),2)

    def test_export_is_actually_queued(self):
        with patch('tasks.export_history.apply_async') as queue:
            result = self.client.post('/api/exports',headers=self.student,json={})
            self.assertEqual(result.status_code,202)
            queue.assert_called_once()
        with patch('tasks.export_history.apply_async',side_effect=ConnectionError('offline')):
            result = self.client.post('/api/exports',headers=self.student,json={})
            self.assertEqual(result.status_code,503)

    def test_search_and_reports(self):
        result = self.client.get('/api/exams?q=Database',headers=self.student)
        self.assertEqual(len(result.json),1)
        result = self.client.get('/api/reports',headers=self.admin)
        self.assertEqual(result.status_code,200)
        self.assertIn('workload',result.json)


if __name__=='__main__':
    unittest.main(verbosity=2)
