"""Cross-profile communication, ownership, notification and decision tests."""
import unittest
from concurrent.futures import ThreadPoolExecutor

import test_workflows as fixtures


class ChangeRequestTests(unittest.TestCase):
    setUp = fixtures.PortalTests.setUp
    tearDown = fixtures.PortalTests.tearDown
    login = fixtures.PortalTests.login
    sql = fixtures.PortalTests.sql
    base = '/api/change-requests'

    def open_thread(self, who, target):
        response = self.client.post(self.base, headers=who, json={
            **target, 'subject':'Timing conflict','message':'Could we discuss moving this session?'})
        self.assertEqual(response.status_code,201,response.json)
        return self.base+'/'+str(response.json['id'])

    def test_direct_requests_visible_only_to_sender_and_chosen_role(self):
        accounts={'student':self.student,'examiner':self.examiner,'admin':self.admin}
        for sender,headers in accounts.items():
            for role,recipient in accounts.items():
                if sender==role: continue
                path=self.open_thread(headers,{'booking_id':1,'recipient_role':role})
                detail=self.client.get(path,headers=recipient).json
                self.assertEqual(detail['recipient_role'],role)
                self.assertEqual(self.client.post(path+'/messages',headers=recipient,json={'message':'Acknowledged'}).status_code,201)
                other=next(account for name,account in accounts.items() if name not in (sender,role))
                self.assertEqual(self.client.get(path,headers=other).status_code,404)
                self.assertFalse(any(r['id']==detail['id'] for r in self.client.get(self.base,headers=other).json))
                self.assertFalse(any(n['type']=='Change request' and n['entity_id']==detail['id'] for n in self.client.get('/api/notifications',headers=other).json))

    def test_booking_conversation_and_decision(self):
        original_booking = self.sql('SELECT * FROM bookings WHERE id=1')
        path = self.open_thread(self.student,{'booking_id':1})
        original_slot = self.sql('SELECT * FROM slots WHERE id=1')
        for who in (self.examiner,self.student,self.admin):
            row = self.client.get(self.base,headers=who).json[0]
            self.assertEqual((row['booking_id'],row['slot_id'],row['message_count']),(1,None,1))
            self.assertEqual(row['status'],'Open')
        for who in (self.examiner,self.student):
            self.assertEqual(self.client.post(path+'/messages',headers=who,json={'message':'I am available at 11.'}).status_code,201)
            self.assertEqual(self.client.post(path+'/decision',headers=who,json={'status':'Approved','message':'Agreed.'}).status_code,403)
        response = self.client.post(path+'/decision',headers=self.admin,json={'status':'Approved','message':'Approved. I will confirm the new time separately.'})
        self.assertEqual(response.status_code,200,response.json)
        for who in (self.examiner,self.student,self.admin):
            detail = self.client.get(path,headers=who).json
            self.assertEqual(detail['status'],'Approved')
            self.assertEqual([m['role'] for m in detail['messages']],['student','examiner','student','admin'])
            self.assertEqual(self.client.post(path+'/messages',headers=who,json={'message':'Late reply'}).status_code,409)
        self.assertEqual(self.sql('SELECT * FROM bookings WHERE id=1'),original_booking)
        self.assertEqual(self.sql('SELECT * FROM slots WHERE id=1'),original_slot)
        self.assertEqual(len(self.sql("SELECT id FROM audit WHERE action='change_request.approved'")),1)
        for who in (self.examiner,self.student):
            alerts=self.client.get('/api/notifications',headers=who).json
            self.assertTrue(any(n['type']=='Change request' and n['entity_id']==detail['id'] and 'approved' in n['message'] for n in alerts))
        self.assertEqual(self.client.get(self.base,headers=self.other).json,[])
        self.assertEqual(self.client.get(path,headers=self.other).status_code,404)
        self.assertEqual(self.client.post(path+'/messages',headers=self.other,json={'message':'Unrelated'}).status_code,404)
        self.assertFalse(any(n['type']=='Change request' for n in self.client.get('/api/notifications',headers=self.other).json))

    def test_slot_requests_follow_current_assignment_and_exclude_students(self):
        path = self.open_thread(self.examiner,{'slot_id':1})
        other_examiner=self.login('arjun','Examiner@123')
        for who in (self.student,self.other,other_examiner):
            self.assertEqual(self.client.get(path,headers=who).status_code,404)
        self.assertEqual(self.client.post(self.base,headers=self.student,json={'slot_id':1,'subject':'New time','message':'Move it.'}).status_code,403)
        self.sql('UPDATE slots SET examiner_id=3 WHERE id=1')
        self.assertEqual(self.client.get(path,headers=self.examiner).status_code,404)
        self.assertEqual(self.client.get(path,headers=other_examiner).status_code,200)
        self.assertEqual(self.client.post(path+'/decision',headers=self.admin,json={'status':'Declined','message':'The room is occupied.'}).status_code,200)
        alerts=self.client.get('/api/notifications',headers=self.student).json
        self.assertFalse(any(n['type']=='Change request' for n in alerts))

    def test_target_validation_and_scoped_creation(self):
        body={'message':'Please discuss.','subject':'Follow up'}
        for args in ({},{'slot_id':1,'booking_id':1},{'booking_id':False},{'booking_id':1,'subject':' '},{'booking_id':1,'message':'x'*2001}):
            self.assertEqual(self.client.post(self.base,headers=self.admin,json={**body,**args}).status_code,400)
        for who,target in [(self.other,{'booking_id':1}),(self.examiner,{'slot_id':2}),(self.admin,{'booking_id':99})]:
            self.assertEqual(self.client.post(self.base,headers=who,json={**body,**target}).status_code,404)
        self.assertEqual(self.client.get(self.base).status_code,401)
        self.assertEqual(self.sql('SELECT * FROM change_requests'),[])
        self.open_thread(self.admin,{'booking_id':1})
        self.open_thread(self.admin,{'slot_id':2})

    def test_simultaneous_admin_decisions_commit_once(self):
        path=self.open_thread(self.student,{'booking_id':1})
        def decide(status):
            with self.app.test_client() as client:
                return client.post(path+'/decision',headers=self.admin,json={'status':status,'message':'Final decision.'}).status_code
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(decide,['Approved','Declined'])),[200,409])
        self.assertEqual(len(self.client.get(path,headers=self.admin).json['messages']),2)
        self.assertEqual(len(self.sql("SELECT id FROM audit WHERE entity_type='change_request'")),1)
