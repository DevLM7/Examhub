"""Extended function and cross-role integration checks using independent API clients."""
import json
import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import jwt
import test_workflows as fixtures
from app import now


class FullMatrixChecks(unittest.TestCase):
    setUp = fixtures.PortalTests.setUp
    tearDown = fixtures.PortalTests.tearDown
    login = fixtures.PortalTests.login
    sql = fixtures.PortalTests.sql

    def call(self, method, path, who, body=None, status=200):
        response = self.client.open('/api'+path, method=method, headers=who,
                                    **({'json':body} if body is not None else {}))
        self.assertEqual(response.status_code,status,(method,path,response.json))
        return response.json

    def exam_body(self, **changes):
        current=now()
        body=dict(course_id=1,name='Integration examination',type='Viva',duration=30,max_marks=100,
                  slot_start=(current-timedelta(days=2)).isoformat(),slot_end=(current+timedelta(days=1)).isoformat(),
                  booking_start=(current+timedelta(days=2)).isoformat(),booking_end=(current+timedelta(days=3)).isoformat(),
                  exam_start=(current+timedelta(days=4)).isoformat(),exam_end=(current+timedelta(days=14)).isoformat(),status='Draft',examiner_ids=[2,3],instructions='Show ID and bring your project.')
        body.update(changes)
        return body

    def slot_body(self, exam_id=2, **changes):
        start=(now()+timedelta(days=10)).replace(hour=14,minute=0,second=0)
        body=dict(exam_id=exam_id,examiner_id=2,starts_at=start.isoformat(),ends_at=(start+timedelta(hours=1)).isoformat(),capacity=2,location='Integration lab',meeting_link='https://example.com/exam')
        body.update(changes)
        return body

    def test_every_protected_route_rejects_missing_login(self):
        routes=[('GET','/me'),('PUT','/me'),('GET','/users'),('POST','/users'),('PUT','/users/4'),
                ('GET','/courses'),('POST','/courses'),('PUT','/courses/1'),('DELETE','/courses/1'),
                ('GET','/exams'),('POST','/exams'),('GET','/exams/1'),('PUT','/exams/1'),('DELETE','/exams/1'),
                ('GET','/exams/1/rubrics'),('PUT','/exams/1/rubrics'),('POST','/exams/1/publish'),
                ('GET','/slots'),('POST','/slots'),('PUT','/slots/1'),('DELETE','/slots/1'),('POST','/slots/1/complete'),
                ('GET','/bookings'),('POST','/bookings'),('POST','/bookings/1/cancel'),('POST','/bookings/1/move'),
                ('PUT','/bookings/1/evaluation'),('GET','/dashboard'),('GET','/reports'),('GET','/notifications'),
                ('GET','/exports'),('POST','/exports'),('GET','/exports/missing/download')]
        for method,path in routes:
            with self.subTest(method=method,path=path):self.call(method,path,{}, {},401)

    def test_role_matrix_for_all_privileged_mutations(self):
        admin_only=[('POST','/users'),('PUT','/users/4'),('POST','/courses'),('PUT','/courses/1'),('DELETE','/courses/1'),
                    ('POST','/exams'),('PUT','/exams/1'),('DELETE','/exams/1'),('PUT','/exams/1/rubrics'),
                    ('POST','/exams/1/publish'),('POST','/bookings/1/move'),('GET','/users'),('GET','/reports')]
        for who in [self.examiner,self.student]:
            for method,path in admin_only:
                with self.subTest(role=who,method=method,path=path):self.call(method,path,who,{},403)
        for who in [self.admin,self.examiner]:
            for method,path in [('POST','/bookings'),('GET','/exports'),('POST','/exports'),('GET','/exports/missing/download')]:
                self.call(method,path,who,{},403)
        for who in [self.admin,self.student]:
            for method,path in [('PUT','/bookings/1/evaluation'),('POST','/slots/1/complete')]:self.call(method,path,who,{},403)
        for method,path in [('POST','/slots'),('PUT','/slots/1'),('DELETE','/slots/1')]:self.call(method,path,self.student,{},403)

    def test_expired_tampered_and_deleted_user_tokens(self):
        for claims in [{'sub':'4','exp':datetime.now(timezone.utc)-timedelta(seconds=1)}, {'sub':'999999'}, {'sub':'not-an-id'}, {'sub':[]},{}]:
            token=jwt.encode(claims,self.app.config['SECRET_KEY'],algorithm='HS256')
            self.call('GET','/me',{'Authorization':'Bearer '+token},status=401)
        token=jwt.encode({'sub':'4'},'different-secret',algorithm='HS256')
        self.call('GET','/me',{'Authorization':'Bearer '+token},status=401)

    def test_registration_validation_and_duplicate_email(self):
        for d in [{},{'name':[],'email':'x@example.com','password':'Student@123'},{'name':'x','email':{},'password':'Student@123'},
                  {'name':'x','email':'invalid','password':'Student@123'},{'name':'x','email':'x@example.com','password':123456789},
                  {'name':'x','email':'x@example.com','password':'short'}]:
            self.call('POST','/register',{},d,400)
        self.call('POST','/register',{},dict(name='Copy',email='STUDENT@emp.local',password='Student@123'),409)
        self.call('POST','/login',{},dict(email=['bad'],password='Student@123'),400)

    def test_exam_crud_and_assignment_sync(self):
        body=self.exam_body(examiner_ids=[3])
        eid=self.call('POST','/exams',self.admin,body)['id']
        self.assertFalse(any(e['id']==eid for e in self.call('GET','/exams',self.examiner)))
        arjun=self.login('arjun','Examiner@123')
        self.assertTrue(any(e['id']==eid for e in self.call('GET','/exams',arjun)))
        self.call('GET',f'/exams/{eid}',self.examiner,status=404)
        self.call('GET',f'/exams/{eid}/rubrics',self.examiner,status=404)
        body.update(name='Renamed assessment',examiner_ids=[2])
        self.call('PUT',f'/exams/{eid}',self.admin,body)
        self.assertEqual(self.call('GET',f'/exams/{eid}',self.examiner)['name'],'Renamed assessment')
        self.assertFalse(any(e['id']==eid for e in self.call('GET','/exams',arjun)))
        self.call('PUT',f'/exams/{eid}/rubrics',self.admin,{'criteria':[dict(name='Criterion',max_marks=100,weight=100)]})
        self.call('DELETE',f'/exams/{eid}',self.admin)
        self.assertFalse(self.sql('SELECT * FROM rubrics WHERE exam_id=?',(eid,)))
        self.assertFalse(self.sql('SELECT * FROM assignments WHERE exam_id=?',(eid,)))

    def test_exam_failed_assignment_rolls_back_and_inputs_validate(self):
        before=len(self.sql('SELECT id FROM exams'))
        self.call('POST','/exams',self.admin,self.exam_body(examiner_ids=[4]),404)
        self.assertEqual(len(self.sql('SELECT id FROM exams')),before)
        for change in [dict(duration=0),dict(duration=True),dict(max_marks='NaN'),dict(type='Other'),dict(status='Other'),dict(course_id=[]),dict(examiner_ids='2'),dict(slot_start='bad'),dict(slot_start='2027-01-01T10:00:00+05:30')]:
            self.call('POST','/exams',self.admin,self.exam_body(**change),400)

    def test_deadline_must_precede_slots_and_duration_must_fit(self):
        body=self.call('GET','/exams/1',self.admin)
        body['booking_end']=(now()+timedelta(days=20)).isoformat()
        self.call('PUT','/exams/1',self.admin,body,400)
        body=self.call('GET','/exams/1',self.admin)
        body['duration']=120
        self.call('PUT','/exams/1',self.admin,body,400)
        body=self.call('GET','/exams/1',self.admin)
        body['examiner_ids']=[3]
        self.call('PUT','/exams/1',self.admin,body,400)

    def test_course_status_creation_and_validation(self):
        cid=self.call('POST','/courses',self.admin,dict(code='HIDDEN1',name='Inactive course',status='Inactive'),201)['id']
        self.assertEqual(next(c for c in self.call('GET','/courses',self.student) if c['id']==cid)['status'],'Inactive')
        self.call('POST','/exams',self.admin,self.exam_body(course_id=cid),400)
        self.call('PUT',f'/courses/{cid}',self.admin,dict(code='HIDDEN1',name='Inactive course',status='wrong'),400)

    def test_people_creation_deactivation_and_reactivation(self):
        uid=self.call('POST','/users',self.admin,dict(name='New Examiner',email='new@emp.local',password='Examiner@123',department='Physics',role='admin'),201)['id']
        headers=self.login('new','Examiner@123')
        self.assertEqual(self.call('GET','/me',headers)['role'],'examiner')
        self.call('PUT',f'/users/{uid}',self.admin,dict(name='New Examiner',active='0'))
        self.call('GET','/dashboard',headers,status=403)
        self.call('POST','/login',{},dict(email='new@emp.local',password='Examiner@123'),401)
        self.call('PUT',f'/users/{uid}',self.admin,dict(name='New Examiner',active=1))
        self.call('GET','/dashboard',headers)
        self.call('PUT','/users/1',self.admin,dict(name='Admin',active=0),400)
        self.call('PUT',f'/users/{uid}',self.admin,dict(name='New Examiner',active='false'),400)

    def test_profile_password_and_shared_names(self):
        self.call('PUT','/me',self.examiner,dict(name='Professor Updated',department='Math',contact='123',password='NewPassword@123'))
        fresh=self.login('examiner','NewPassword@123')
        self.assertEqual(self.call('GET','/me',fresh)['department'],'Math')
        self.call('POST','/login',{},dict(email='examiner@emp.local',password='Examiner@123'),401)
        self.assertEqual(next(s for s in self.call('GET','/slots',self.student) if s['id']==1)['examiner'],'Professor Updated')
        self.assertEqual(next(b for b in self.call('GET','/bookings',self.admin) if b['id']==1)['examiner'],'Professor Updated')

    def test_slot_crud_capacity_assignment_and_bad_inputs(self):
        body=self.slot_body()
        sid=self.call('POST','/slots',self.examiner,body)['id']
        body.update(capacity=3,location='Updated lab')
        self.call('PUT',f'/slots/{sid}',self.examiner,body)
        s=next(s for s in self.call('GET','/slots',self.student) if s['id']==sid)
        self.assertEqual((s['capacity'],s['location']),(3,'Updated lab'))
        self.call('DELETE',f'/slots/{sid}',self.examiner)
        self.assertEqual(next(s for s in self.call('GET','/slots',self.admin) if s['id']==sid)['status'],'Cancelled')
        self.call('PUT',f'/slots/{sid}',self.admin,body,400)
        for change in [dict(capacity=0),dict(capacity=1.5),dict(capacity=True),dict(starts_at='bad'),dict(meeting_link='javascript:alert(1)'),dict(meeting_link='http://[')]:
            self.call('POST','/slots',self.admin,self.slot_body(**change),400)
        self.call('POST','/slots',self.admin,self.slot_body(examiner_id=4),404)

    def test_deactivated_examiner_and_course_cannot_receive_bookings(self):
        self.call('PUT','/users/2',self.admin,dict(name='Dr. Meera Sharma',active=0),409)
        self.call('POST','/bookings/1/move',self.admin,dict(slot_id=2,reason='Change of examiner'))
        self.call('PUT','/users/2',self.admin,dict(name='Dr. Meera Sharma',active=0))
        s=next(s for s in self.call('GET','/slots',self.other) if s['id']==1)
        self.assertFalse(s['can_book'])
        self.call('POST','/bookings',self.other,dict(slot_id=1),409)
        self.call('PUT','/users/2',self.admin,dict(name='Dr. Meera Sharma',active=1))
        self.call('PUT','/courses/1',self.admin,dict(code='CS2001',name='Modern Application Development',status='Inactive'))
        self.call('POST','/bookings',self.other,dict(slot_id=1),409)

    def test_deadline_boundary_and_status_gates(self):
        deadline=self.sql('SELECT booking_end FROM exams WHERE id=1')[0]['booking_end']
        with patch('app.now',return_value=datetime.fromisoformat(deadline)):
            self.call('POST','/bookings',self.other,dict(slot_id=2),400)
            self.call('POST','/bookings/1/cancel',self.student,{},400)
            self.assertFalse(next(s for s in self.call('GET','/slots',self.student) if s['id']==1)['can_book'])
        self.sql("UPDATE exams SET status='Closed' WHERE id=1")
        self.call('POST','/bookings',self.other,dict(slot_id=2),400)

    def test_admin_move_syncs_every_profile_and_capacity(self):
        self.call('POST','/bookings/1/move',self.admin,dict(slot_id=2))
        self.assertFalse(any(b['id']==1 for b in self.call('GET','/bookings',self.examiner)))
        arjun=self.login('arjun','Examiner@123')
        b=next(b for b in self.call('GET','/bookings',arjun) if b['id']==1)
        self.assertEqual(b['student'],'Aarav Patel')
        b=next(b for b in self.call('GET','/bookings',self.student) if b['id']==1)
        self.assertEqual(b['examiner'],'Prof. Arjun Rao')
        slots=self.call('GET','/slots',self.admin)
        self.assertEqual(next(s for s in slots if s['id']==1)['available_seats'],4)
        self.assertEqual(next(s for s in slots if s['id']==2)['available_seats'],3)
        self.assertEqual(self.call('GET','/dashboard',self.examiner)['counts']['pending'],0)
        self.assertEqual(self.call('GET','/dashboard',arjun)['counts']['pending'],1)
        self.assertTrue(any('moved' in n['message'] for n in self.call('GET','/notifications',self.student)))

    def test_admin_slot_reschedule_syncs_names_times_and_ownership(self):
        body=self.sql('SELECT * FROM slots WHERE id=1')[0]
        body.update(examiner_id=3,starts_at=(now()+timedelta(days=6)).isoformat(),ends_at=(now()+timedelta(days=6,hours=1)).isoformat(),location='New room')
        self.call('PUT','/slots/1',self.admin,body)
        b=next(b for b in self.call('GET','/bookings',self.student) if b['id']==1)
        self.assertEqual((b['examiner'],b['starts_at'],b['location']),('Prof. Arjun Rao',body['starts_at'],'New room'))
        self.assertFalse(any(b['id']==1 for b in self.call('GET','/bookings',self.examiner)))
        self.assertTrue(any('rescheduled' in n['message'] for n in self.call('GET','/notifications',self.student)))

    def test_rollback_when_slot_capacity_reduced_below_booked_count(self):
        self.call('POST','/bookings',self.other,dict(slot_id=1),201)
        body=self.sql('SELECT * FROM slots WHERE id=1')[0]
        body.update(capacity=1,location='Should not save')
        self.call('PUT','/slots/1',self.admin,body,400)
        original=self.sql('SELECT * FROM slots WHERE id=1')[0]
        self.assertEqual(original['capacity'],4)
        self.assertNotEqual(original['location'],'Should not save')

    def test_published_history_cannot_reopen_or_change_schedules(self):
        body=self.call('GET','/exams/4',self.admin)
        body['status']='Booking Open'
        self.call('PUT','/exams/4',self.admin,body,400)
        body=self.call('GET','/exams/4',self.admin)
        body['max_marks']='not-a-number'
        self.call('PUT','/exams/4',self.admin,body,400)
        self.call('POST','/slots',self.admin,self.slot_body(exam_id=4),400)
        self.call('DELETE','/slots/4',self.admin,{},400)
        self.call('POST','/bookings/2/cancel',self.admin,{},400)
        self.call('POST','/bookings/2/move',self.admin,dict(slot_id=1),400)

    def test_rubric_nested_validation_and_complete_roundtrip(self):
        for criteria in [[],['invalid'],[dict(name=[],max_marks=10,weight=100)],[dict(name='Criterion',max_marks=10,weight=100,description=[])],
                         [dict(name='Criterion',max_marks=10,weight=float('inf'))]]:
            self.call('PUT','/exams/1/rubrics',self.admin,dict(criteria=criteria),400)
        payload=dict(criteria=[dict(name='Theory',max_marks=70,weight=70,description='Explain'),dict(name='Demo',max_marks=30,weight=30,description='Show')])
        self.call('PUT','/exams/1/rubrics',self.admin,payload)
        for role in [self.admin,self.examiner,self.student]:
            rubric=self.call('GET','/exams/1/rubrics',role)
            self.assertEqual([r['name'] for r in rubric],['Theory','Demo'])
            self.assertEqual(sum(r['weight'] for r in rubric),100)

    def test_full_lifecycle_from_empty_exam_across_all_profiles(self):
        t=now()
        body=self.exam_body(examiner_ids=[2])
        eid=self.call('POST','/exams',self.admin,body)['id']
        rubric=dict(criteria=[dict(name='Theory',max_marks=70,weight=70),dict(name='Demo',max_marks=30,weight=30)])
        self.call('PUT',f'/exams/{eid}/rubrics',self.admin,rubric)
        body['status']='Slot Creation'
        self.call('PUT',f'/exams/{eid}',self.admin,body)
        sid=self.call('POST','/slots',self.examiner,self.slot_body(exam_id=eid,capacity=1))['id']
        body['status']='Booking Open'
        self.call('PUT',f'/exams/{eid}',self.admin,body)
        with patch('app.now',return_value=t+timedelta(days=2,hours=1)):
            bid=self.call('POST','/bookings',self.other,dict(slot_id=sid),201)['id']
        self.assertTrue(any(b['id']==bid for b in self.call('GET','/bookings',self.admin)))
        self.assertTrue(any(b['id']==bid for b in self.call('GET','/bookings',self.examiner)))
        self.assertEqual(next(s for s in self.call('GET','/slots',self.admin) if s['id']==sid)['status'],'Full')
        with patch('app.now',return_value=t+timedelta(days=11)):
            criteria=self.call('GET',f'/exams/{eid}/rubrics',self.examiner)
            scores={str(criteria[0]['id']):10,str(criteria[1]['id']):4}
            partial={str(criteria[0]['id']):10}
            self.call('PUT',f'/bookings/{bid}/evaluation',self.examiner,dict(scores=partial,draft=True))
            draft=next(b for b in self.call('GET','/bookings',self.examiner) if b['id']==bid)
            self.assertEqual(draft['evaluation_status'],'Draft')
            self.assertIsNone(next(b for b in self.call('GET','/bookings',self.other) if b['id']==bid)['scores'])
            result=self.call('PUT',f'/bookings/{bid}/evaluation',self.examiner,dict(scores=scores,remarks='Clear demonstration.'))
            self.call('PUT',f'/bookings/{bid}/evaluation',self.examiner,dict(scores=scores),409)
            self.assertEqual(result['total'],14)
            self.assertIsNone(next(b for b in self.call('GET','/bookings',self.other) if b['id']==bid)['marks'])
            self.call('POST',f'/slots/{sid}/complete',self.examiner,{})
            self.assertEqual(self.call('GET',f'/exams/{eid}',self.admin)['status'],'Completed')
            self.call('POST',f'/exams/{eid}/publish',self.admin,{})
        result=next(b for b in self.call('GET','/bookings',self.other) if b['id']==bid)
        self.assertEqual((result['marks'],result['remarks'],result['status']),(14,'Clear demonstration.','Completed'))
        self.assertEqual(self.call('GET','/dashboard',self.other)['counts']['results'],1)
        self.assertFalse(any(b['id']==bid for b in self.call('GET','/bookings',self.student)))
        self.assertTrue(any('Results published' in n['message'] for n in self.call('GET','/notifications',self.other)))
        self.assertTrue(any(a['action']=='results.published' for a in self.call('GET','/dashboard',self.admin)['activity']))

    def test_monthly_report_counts_and_reminder_details(self):
        import tasks
        t=now(); end=t.replace(day=1,hour=0,minute=0,second=0);start=(end-timedelta(days=1)).replace(day=1)
        self.sql('UPDATE slots SET starts_at=? WHERE id=3',((start+timedelta(days=5)).isoformat(),))
        self.sql('UPDATE slots SET starts_at=? WHERE id=1',((t+timedelta(hours=3)).isoformat(),))
        deliveries=[]
        with patch.object(tasks,'INSTANCE',self.instance),patch.object(tasks,'deliver',side_effect=lambda *x:deliveries.append(x)):
            report=tasks.monthly_report.run()
            self.assertEqual(report,dict(conducted=1,evaluated=1,completed=1,pending=0))
            self.assertEqual(tasks.daily_reminders.run(),1)
        self.assertIn('Dr. Meera Sharma',deliveries[0][2])
        reminder=deliveries[1][2]
        for required in ['Application Development Viva','Dr. Meera Sharma','Bring your student ID.','Date and time','End time']:
            self.assertIn(required,reminder)

    def test_export_unpublished_privacy_idempotence_and_failure_state(self):
        import tasks
        self.sql("INSERT INTO jobs(id,user_id,status) VALUES('repeat',4,'Pending')")
        with patch.object(tasks,'INSTANCE',self.instance):
            filename=tasks.export_history.run('repeat')
            first=self.sql("SELECT COUNT(*) AS n FROM notifications WHERE message LIKE '%export is ready%'")[0]['n']
            self.assertEqual(tasks.export_history.run('repeat'),filename)
            self.assertEqual(self.sql("SELECT COUNT(*) AS n FROM notifications WHERE message LIKE '%export is ready%'")[0]['n'],first)
            rows=(self.instance/'exports'/filename).read_text(encoding='utf-8-sig').splitlines()
            self.assertTrue(any('Application Development Viva' in line and ',,Booked' in line for line in rows))
            self.sql("INSERT INTO jobs(id,user_id,status) VALUES('broken',4,'Pending')")
            with patch('tasks.csv.writer',side_effect=OSError('test disk failure')):
                with self.assertRaises(OSError):tasks.export_history.run('broken')
            self.assertEqual(self.sql("SELECT status FROM jobs WHERE id='broken'")[0]['status'],'Failed')
            self.call('GET','/exports/broken/download',self.student,status=409)

    def test_csv_formula_escape_and_missing_routes(self):
        from tasks import csv_cell
        for text in ['=1+1','+cmd','-cmd','@SUM(1)','\tvalue','\rvalue']:self.assertEqual(csv_cell(text),"'"+text)
        self.assertEqual(csv_cell(None),'')
        self.assertEqual(csv_cell('Normal'),'Normal')
        self.call('GET','/missing',self.admin,status=404)
        self.call('PATCH','/me',self.admin,{},405)
        response=self.client.post('/api/login',data='not json',content_type='application/json')
        self.assertEqual(response.status_code,400)


if __name__=='__main__':unittest.main(verbosity=2)
