"""Cache contract, live Celery worker/scheduler and loopback SMTP integration.

The default worker transport here is Celery's in-memory TEST transport. This does not
claim a live Redis integration. Set EMP_INTEGRATION_REDIS_URL to test a real server.
"""
import os
import socketserver
import threading
import time
import unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

import redis
import test_workflows as fixtures
from app import create_app, now


class RedisDouble:
    def __init__(self):
        self.values={};self.expiries={};self.clock=0;self.hits=0
    def get(self,key):
        if self.expiries.get(key,float('inf'))<=self.clock:self.values.pop(key,None)
        value=self.values.get(key)
        if value is not None:self.hits+=1
        return value
    def incr(self,key):
        value=int(self.values.get(key,b'0'))+1;self.values[key]=str(value).encode();return value
    def setex(self,key,ttl,value):
        self.values[key]=value.encode();self.expiries[key]=self.clock+ttl


class CacheContractChecks(unittest.TestCase):
    tearDown=fixtures.PortalTests.tearDown
    login=fixtures.PortalTests.login
    sql=fixtures.PortalTests.sql
    def setUp(self):
        self.cache=RedisDouble()
        self.patcher=patch('app.redis.Redis.from_url',return_value=self.cache)
        self.patcher.start();self.addCleanup(self.patcher.stop)
        fixtures.PortalTests.setUp(self)
    def test_cache_hits_expiry_and_admin_mutation_invalidation(self):
        first=self.client.get('/api/exams',headers=self.admin).json
        key=next(k for k in self.cache.values if k.endswith(':exams'))
        self.assertEqual(self.cache.expiries[key]-self.cache.clock,300)
        self.sql("UPDATE exams SET name='Changed outside API' WHERE id=1")
        cached=self.client.get('/api/exams',headers=self.admin).json
        self.assertEqual(first,cached)
        self.cache.clock+=301
        expired=self.client.get('/api/exams',headers=self.admin).json
        self.assertEqual(next(e for e in expired if e['id']==1)['name'],'Changed outside API')
        self.client.put('/api/courses/1',headers=self.admin,json=dict(code='CSNEW',name='Renamed course',status='Active'))
        fresh=self.client.get('/api/exams',headers=self.student).json
        self.assertEqual(next(e for e in fresh if e['id']==1)['code'],'CSNEW')
    def test_profile_rename_invalidates_cached_schedule(self):
        self.client.get('/api/slots',headers=self.student)
        result=self.client.put('/api/me',headers=self.examiner,json=dict(name='Renamed Faculty'))
        self.assertEqual(result.status_code,200)
        fresh=self.client.get('/api/slots',headers=self.student).json
        self.assertEqual(next(s for s in fresh if s['id']==1)['examiner'],'Renamed Faculty')
    def test_rubric_save_invalidates_and_student_filters_remain_private(self):
        old=self.client.get('/api/exams/1/rubrics',headers=self.student).json
        result=self.client.put('/api/exams/1/rubrics',headers=self.admin,json={'criteria':[dict(name='Revised',max_marks=100,weight=100)]})
        self.assertEqual(result.status_code,200)
        fresh=self.client.get('/api/exams/1/rubrics',headers=self.examiner).json
        self.assertEqual(fresh[0]['name'],'Revised')
        self.client.get('/api/exams',headers=self.admin)
        student=self.client.get('/api/exams',headers=self.student).json
        self.assertFalse(any(e['status']=='Draft' for e in student))
    def test_cached_seats_refresh_after_booking_and_cancellation(self):
        self.client.get('/api/slots',headers=self.student)
        result=self.client.post('/api/bookings',headers=self.other,json={'slot_id':1})
        self.assertEqual(result.status_code,201)
        slot=next(s for s in self.client.get('/api/slots',headers=self.admin).json if s['id']==1)
        self.assertEqual(slot['available_seats'],2)
        self.client.post(f'/api/bookings/{result.json["id"]}/cancel',headers=self.other,json={})
        slot=next(s for s in self.client.get('/api/slots',headers=self.admin).json if s['id']==1)
        self.assertEqual(slot['available_seats'],3)
    def test_database_namespaces_are_isolated_and_corrupt_cache_recovers(self):
        self.client.get('/api/exams',headers=self.admin)
        key=next(k for k in self.cache.values if k.endswith(':exams'))
        self.cache.values[key]=b'not JSON'
        self.assertEqual(self.client.get('/api/exams',headers=self.admin).status_code,200)
        other=create_app({'DATABASE':str(self.instance/'other.sqlite3'),'INSTANCE':str(self.instance/'other'),'SECRET_KEY':'another-test-secret-for-isolation'})
        self.assertNotEqual(other.emp_cache_prefix,self.app.emp_cache_prefix)


class SMTPSink(socketserver.StreamRequestHandler):
    def handle(self):
        self.wfile.write(b'220 localhost EMP test SMTP\r\n');self.wfile.flush()
        while True:
            line=self.rfile.readline()
            if not line:return
            verb=line.split(b' ',1)[0].strip().upper()
            if verb in (b'EHLO',b'HELO'):reply=b'250 localhost\r\n'
            elif verb in (b'MAIL',b'RCPT',b'RSET',b'NOOP'):reply=b'250 OK\r\n'
            elif verb==b'DATA':
                self.wfile.write(b'354 End with dot\r\n');self.wfile.flush();parts=[]
                while True:
                    part=self.rfile.readline()
                    if part in (b'.\r\n',b''):break
                    parts.append(part[1:] if part.startswith(b'..') else part)
                self.server.messages.append(b''.join(parts));reply=b'250 Accepted\r\n'
            elif verb==b'QUIT':self.wfile.write(b'221 Bye\r\n');self.wfile.flush();return
            else:reply=b'502 Not implemented\r\n'
            self.wfile.write(reply);self.wfile.flush()


class WorkerAndSchedulerChecks(unittest.TestCase):
    setUp=fixtures.PortalTests.setUp
    tearDown=fixtures.PortalTests.tearDown
    login=fixtures.PortalTests.login
    sql=fixtures.PortalTests.sql

    def until(self,condition,timeout=12):
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            result=condition()
            if result:return result
            time.sleep(.1)
        self.fail('Timed out waiting for worker-side effect')

    def test_real_worker_export_scheduler_dispatch_and_smtp(self):
        import tasks
        from celery.beat import Scheduler
        from celery.contrib.testing.worker import start_worker
        smtp=socketserver.ThreadingTCPServer(('127.0.0.1',0),SMTPSink)
        smtp.daemon_threads=True;smtp.messages=[]
        thread=threading.Thread(target=smtp.serve_forever,daemon=True);thread.start()
        original_broker=tasks.celery.conf.broker_url
        original_backend=tasks.celery.conf.result_backend
        original_schedule=tasks.celery.conf.beat_schedule
        # With a real Redis URL this same test covers real queue/result transport too.
        broker=os.getenv('EMP_INTEGRATION_REDIS_URL','memory://')
        backend=broker if broker.startswith('redis://') else 'cache+memory://'
        tasks.celery.conf.update(broker_url=broker,result_backend=backend,task_default_queue='emp-integration-tests')
        try:
            self.sql('UPDATE slots SET starts_at=? WHERE id=1',((now()+timedelta(hours=3)).isoformat(),))
            environment={'SMTP_HOST':'127.0.0.1','SMTP_PORT':str(smtp.server_address[1]),'SMTP_TLS':'0','SMTP_USER':''}
            with patch.object(tasks,'INSTANCE',self.instance),patch.dict(os.environ,environment):
                with start_worker(tasks.celery,pool='solo',concurrency=1,perform_ping_check=False,loglevel='ERROR',shutdown_timeout=15):
                    result=self.client.post('/api/exports',headers=self.student,json={})
                    self.assertEqual(result.status_code,202,result.json)
                    jid=result.json['id']
                    self.until(lambda:self.sql('SELECT status FROM jobs WHERE id=?',(jid,))[0]['status']=='Completed')
                    with self.client.get(f'/api/exports/{jid}/download',headers=self.student) as response:
                        self.assertEqual(response.status_code,200)
                        self.assertIn(b'Student ID',response.data)
                    self.assertTrue(any('export is ready' in n['message'] for n in self.client.get('/api/notifications',headers=self.student).json))
                    # Configure only the TEST scheduler's interval; production remains crontab.
                    tasks.celery.conf.beat_schedule={'integration-reminder':{'task':'emp.daily_reminders','schedule':.2}}
                    scheduler=Scheduler(app=tasks.celery,max_interval=.1)
                    time.sleep(.25)
                    scheduler.tick()
                    self.until(lambda:len(smtp.messages)>=1)
                    tasks.monthly_report.delay()
                    self.until(lambda:len(smtp.messages)>=2)
                    from email import policy
                    from email.parser import BytesParser
                    messages=[BytesParser(policy=policy.default).parsebytes(m) for m in smtp.messages]
                    subjects=[str(m['Subject']) for m in messages]
                    self.assertTrue(any('Reminder: Application Development Viva' in s for s in subjects))
                    self.assertTrue(any('Examination report' in s for s in subjects))
                    reminder=next(m for m in messages if str(m['Subject']).startswith('Reminder:'))
                    self.assertEqual(reminder['To'],'student@emp.local')
                    self.assertIn('Dr. Meera Sharma',reminder.get_body(preferencelist=('html',)).get_content())
                    self.assertEqual(len(list((self.instance/'reports').glob('*.html'))),1)
                    scheduler.close()
        finally:
            smtp.shutdown();smtp.server_close();thread.join(timeout=3)
            tasks.celery.conf.update(broker_url=original_broker,result_backend=original_backend,beat_schedule=original_schedule,task_default_queue='celery')

    def test_production_crontab_schedule_and_timezone(self):
        import tasks
        from celery.schedules import crontab
        self.assertEqual(tasks.celery.conf.timezone,os.getenv('EMP_TIMEZONE','Asia/Kolkata'))
        daily=tasks.celery.conf.beat_schedule['daily-examination-reminders']['schedule']
        monthly=tasks.celery.conf.beat_schedule['monthly-admin-report']['schedule']
        self.assertIsInstance(daily,crontab);self.assertIsInstance(monthly,crontab)
        self.assertEqual(daily.hour,{8});self.assertEqual(daily.minute,{0})
        self.assertEqual(monthly.day_of_month,{1});self.assertEqual(monthly.hour,{7})


@unittest.skipUnless(os.getenv('EMP_INTEGRATION_REDIS_URL'),'Live Redis server unavailable; set EMP_INTEGRATION_REDIS_URL to enable')
class LiveRedisChecks(unittest.TestCase):
    def test_connection_cache_commands_and_expiry(self):
        import uuid
        client=redis.Redis.from_url(os.environ['EMP_INTEGRATION_REDIS_URL'],socket_timeout=2)
        key='emp:integration:'+uuid.uuid4().hex
        try:
            self.assertTrue(client.ping())
            client.setex(key,60,'cached')
            self.assertEqual(client.get(key),b'cached')
            self.assertGreater(client.ttl(key),0)
        finally:client.delete(key)


if __name__=='__main__':unittest.main(verbosity=2)
