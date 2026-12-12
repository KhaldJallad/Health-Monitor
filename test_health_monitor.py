import contextlib
import io
import json
import os
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock, patch
import health_monitor as monitor


class MonitorTests(unittest.TestCase):
    def test_number_types(self):
        cases = [(10,'int'),(-10,'int'),(0,'int'),(10.5,'float'),(10.0,'float'),
                 ('10','int'),('-10','int'),('10.5','float'),('10.0','float'),
                 (Decimal('10.5'),'float'),(Decimal('10'),'float'),('ON','string'),
                 ('OFF','string'),(None,'string'),(True,'string'),(False,'string'),
                 (float('inf'),'string'),('NaN','string')]
        for value, expected in cases:
            with self.subTest(value=value):
                self.assertEqual(monitor.check_numbers(value), expected)

    def test_health_thresholds(self):
        for usage, slow, threads, expected in [(10,1,2,'HEALTHY'),(70,5,10,'WARNING'),
                                                (90,10,25,'CRITICAL'),(None,None,None,'UNKNOWN')]:
            with self.subTest(expected=expected):
                result = monitor.health_check({'max_connections':100,'threads_connected':usage,
                                              'threads_running':threads},
                                             {'slow_query_percentage':slow}, [])
                self.assertEqual(result['overall_status'],expected)
                self.assertEqual(result['total_alerts'],result['critical_count']+result['warning_count'])

    def test_long_queries(self):
        rows = [dict(process_id=i,database_name='demo',user='tester',time_seconds=t,command=c,query='SELECT 1')
                for i,(t,c) in enumerate([(29,'Query'),(30,'Query'),(60,'Query'),(999,'Daemon')])]
        result = monitor.health_check({'max_connections':100,'threads_connected':1,'threads_running':1},
                                      {'slow_query_percentage':0},rows)
        self.assertEqual((result['warning_count'],result['critical_count']),(1,1))

    def test_report_success(self):
        with tempfile.TemporaryDirectory() as d, patch.object(monitor.os,'getcwd',return_value=d):
            result = monitor.create_report({'hostname':'test'},[],[],[],{}, {'overall_status':'HEALTHY'})
            self.assertTrue(result['success'])
            data = json.loads(Path(result['path']).read_text(encoding='utf-8'))
            self.assertEqual(data['health_check']['overall_status'],'HEALTHY')
            self.assertEqual(len(list((Path(d)/'reports').iterdir())),1)

    def test_serialization_failure(self):
        with tempfile.TemporaryDirectory() as d, patch.object(monitor.os,'getcwd',return_value=d):
            result = monitor.create_report({'bad':object()},[],[],[],{}, {})
            self.assertFalse(result['success'])
            self.assertFalse((Path(d)/'reports').exists())

    def test_publish_failure(self):
        with tempfile.TemporaryDirectory() as d, patch.object(monitor.os,'getcwd',return_value=d):
            folder = Path(d)/'reports'; folder.mkdir()
            previous = folder/'previous.json'; previous.write_text('{}')
            with patch.object(monitor.os,'replace',side_effect=PermissionError('publish denied')):
                result = monitor.create_report({},[],[],[],{}, {})
            self.assertFalse(result['success'])
            self.assertEqual(list(folder.iterdir()),[previous])

    def test_cleanup_failure(self):
        with tempfile.TemporaryDirectory() as d, patch.object(monitor.os,'getcwd',return_value=d):
            with patch.object(monitor.os,'replace',side_effect=PermissionError('publish denied')), \
                 patch.object(monitor.os,'remove',side_effect=PermissionError('cleanup denied')):
                result = monitor.create_report({},[],[],[],{}, {})
            self.assertIn('publish denied',result['message'])
            self.assertIn('cleanup denied',result['cleanup_error'])

    def test_close_both_resources(self):
        conn, cursor = Mock(), Mock()
        cursor.close.side_effect = RuntimeError('cursor failed')
        errors = monitor.close_database(conn,cursor)
        conn.close.assert_called_once()
        self.assertEqual(len(errors),1)

    def test_main_connection_failure(self):
        with patch.object(monitor,'load_dotenv'), patch.object(monitor,'sql_connection',side_effect=RuntimeError('offline')), contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(monitor.main(),1)
            self.assertIn('offline',err.getvalue())

    def test_main_success(self):
        conn,cursor = Mock(),Mock()
        with patch.object(monitor,'load_dotenv'), patch.object(monitor,'sql_connection',return_value=(conn,cursor)), \
             patch.object(monitor,'get_mysql_server_info',return_value={'max_connections':100,'threads_connected':1,'threads_running':1}), \
             patch.object(monitor,'get_database_size',return_value=[]), patch.object(monitor,'get_largest_tables',return_value=[]), \
             patch.object(monitor,'get_active_processes',return_value=[]), patch.object(monitor,'get_slow_queries_info',return_value={'slow_query_percentage':0}), \
             patch.object(monitor,'create_report',return_value={'success':True,'message':'OK','path':'demo.json'}), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(monitor.main(),0)
            self.assertIn('demo.json',out.getvalue())
        cursor.close.assert_called_once(); conn.close.assert_called_once()


if __name__ == '__main__':
    unittest.main()
