"""Regression checks for the ExamHub specification and migrations."""
import sqlite3
import unittest
from datetime import timedelta
from unittest.mock import patch

import test_workflows as fixtures
from app import now


class ExamHubChecks(unittest.TestCase):
    setUp=fixtures.PortalTests.setUp
    tearDown=fixtures.PortalTests.tearDown
    login=fixtures.PortalTests.login
    sql=fixtures.PortalTests.sql

    def test_logout_revokes_token_and_notifications_are_private(self):
        notifications=self.client.get('/api/notifications',headers=self.student).json
        nid=notifications[0]['id']
        self.assertEqual(self.client.patch('/api/notifications/read',headers=self.other,json={'id':nid}).status_code,404)
        self.assertEqual(self.client.patch('/api/notifications/read',headers=self.student,json={'id':nid}).status_code,200)
        self.assertEqual(self.client.get('/api/notifications',headers=self.student).json[0]['read'],1)
        self.client.post('/api/logout',headers=self.student,json={})
        self.assertEqual(self.client.get('/api/me',headers=self.student).status_code,401)
        self.assertEqual(self.client.get('/api/me',headers=self.other).status_code,200)

    def test_profile_can_save_roundtrip_and_paginate(self):
        me=self.client.get('/api/me',headers=self.student).json
        me.update(enrollment='2026-001',program='Computing',academic_year='2')
        updated=self.client.put('/api/me',headers=self.student,json=me)
        self.assertEqual(updated.status_code,200)
        self.assertEqual(updated.json['academic_year'],'2')
        people=self.client.get('/api/users?q=2026-001&page=1&per_page=1',headers=self.admin).json
        self.assertEqual(people['total'],1)
        self.assertEqual(people['items'][0]['program'],'Computing')
        self.assertEqual(self.client.get('/api/exams?page=0',headers=self.student).status_code,400)

    def test_subject_seeding_is_repeatable_and_retains_student_history(self):
        for _ in range(2):
            result=self.app.test_cli_runner().invoke(args=['seed-demo'])
            self.assertEqual(result.exit_code,0,result.output)
        subjects=self.client.get('/api/exams',headers=self.examiner).json
        self.assertEqual(len([e for e in subjects if e['slot_creation_open']]),6)
        self.assertEqual(len(self.client.get('/api/bookings',headers=self.student).json),2)

    def test_monthly_delivery_retry_and_reminder_deduplication(self):
        import tasks
        self.sql('UPDATE slots SET starts_at=? WHERE id=1',((now()+timedelta(hours=2)).isoformat(),))
        with patch.object(tasks,'INSTANCE',self.instance),patch.dict('os.environ',{'SMTP_HOST':''}):
            with patch.object(tasks,'deliver',side_effect=OSError('offline')):
                tasks.monthly_report.run()
            report=self.client.get('/api/reports',headers=self.admin).json['monthly'][0]
            self.assertEqual(report['delivery_status'],'Failed')
            tasks.dispatch_mail.run()
            tasks.monthly_report.run()
            tasks.daily_reminders.run()
            tasks.daily_reminders.run()
            messages=list((self.instance/'outbox').glob('*.eml'))
            self.assertEqual(len(messages),2)
            self.assertEqual(self.sql("SELECT attempts FROM delivery_logs WHERE kind='Reminder'")[0]['attempts'],1)
            report=self.client.get('/api/reports/monthly/'+report['period'],headers=self.admin)
            self.assertEqual(report.json['delivery_status'],'Captured locally')
            self.assertIn('ExamHub',report.json['content'])
            self.assertEqual(self.client.get('/api/reports/monthly/'+report.json['period'],headers=self.student).status_code,403)
