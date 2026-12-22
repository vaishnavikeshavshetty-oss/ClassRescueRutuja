import tempfile
import unittest
from pathlib import Path
import app as cr


class ClassRescueTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        cr.DB_PATH = Path(self.tmp.name) / 'test.db'
        cr.init_db(reset=True)
        self.client = cr.app.test_client()

    def tearDown(self):
        self.tmp.cleanup()

    def test_exact_sample_data(self):
        data = self.client.get('/api/state').get_json()['schedule']
        self.assertEqual(len(data), 4)
        self.assertEqual((data[0]['class_name'], data[0]['subject'], data[0]['faculty'], data[0]['room']), ('SY-A', 'DSA', 'Patil', '301'))

    def test_teacher_disruption_requires_confirmation(self):
        preview = self.client.post('/api/disruptions', json={'message': 'Patil sir is on leave after 11'}).get_json()
        self.assertEqual(preview['proposals'][0]['after']['faculty'], 'Deshmukh')
        self.assertEqual(preview['proposals'][0]['after']['class_name'], 'SY-B')
        self.assertEqual(self.client.get('/api/state').get_json()['schedule'][2]['faculty'], 'Patil')
        result = self.client.post('/api/confirm', json={'message': 'Patil sir is on leave after 11'}).get_json()
        self.assertEqual(result['schedule'][2]['faculty'], 'Deshmukh')
        self.assertEqual(result['clashes'], [])

    def test_second_lab_disruption_uses_updated_timetable(self):
        self.client.post('/api/confirm', json={'message': 'Patil sir is on leave after 11'})
        preview = self.client.post('/api/disruptions', json={'message': 'Lab 2 PCs are down today'}).get_json()
        self.assertEqual(preview['proposals'][0]['after']['room'], 'Lab 1')
        self.assertEqual(preview['proposals'][0]['after']['time'], '12:00–1:00')
        result = self.client.post('/api/confirm', json={'message': 'Lab 2 PCs are down today'}).get_json()
        self.assertEqual(result['clashes'], [])
        self.assertEqual(result['schedule'][0]['faculty'], 'Deshmukh')
        self.assertEqual(result['schedule'][1]['room'], 'Lab 1')

    def test_unclear_message_requests_clarification(self):
        response = self.client.post('/api/disruptions', json={'message': 'Something happened'})
        self.assertEqual(response.status_code, 400)
        self.assertIn('couldn\'t identify', response.get_json()['clarification'])

    def test_clash_validator_detects_all_three_types(self):
        sample = [
            {'start': 10, 'end': 11, 'class_name': 'A', 'faculty': 'X', 'room': '1'},
            {'start': 10, 'end': 11, 'class_name': 'A', 'faculty': 'X', 'room': '1'},
        ]
        errors = cr.validate_no_clashes(sample)
        self.assertEqual(len(errors), 3)

    def test_health_and_reset(self):
        self.assertEqual(self.client.get('/health').get_json()['status'], 'ok')
        self.client.post('/api/confirm', json={'message': 'Patil sir is on leave after 11'})
        self.client.post('/api/reset')
        state = self.client.get('/api/state').get_json()
        self.assertEqual(state['events'], [])
        self.assertEqual(state['schedule'][2]['faculty'], 'Patil')


if __name__ == '__main__':
    unittest.main()
