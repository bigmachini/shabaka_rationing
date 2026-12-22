from unittest.mock import patch

from odoo.tests.common import TransactionCase


class TestRationPlan(TransactionCase):

    def setUp(self):
        super().setUp()
        tariff_type = self.env['shabaka_water.device_tariff_type'].search([], limit=1)
        self.device = self.env['shabaka_water.device'].create({
            'name': 'RATION-1', 'dev_eui': 'aabbccddeeff0011', 'device_tariff_type_id': tariff_type.id,
        })
        self.plan = self.env['shabaka_rationing.plan'].create({'device_id': self.device.id, 'limit': 1.0})
        self.calls = []
        for cmd in ('open_valve', 'close_valve', 'get_reading'):
            patcher = patch.object(type(self.device), cmd, autospec=True,
                                   side_effect=lambda rec, c=cmd: self.calls.append(c))
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_baseline_then_close_at_limit(self):
        self.plan.start_day()
        self.assertTrue(self.plan.baseline_pending)
        self.plan.process_reading(100.0)
        self.assertFalse(self.plan.baseline_pending)
        self.assertEqual(self.plan.baseline, 100.0)
        self.plan.process_reading(100.5)
        self.assertFalse(self.plan.closed)
        self.plan.process_reading(101.0)
        self.assertTrue(self.plan.closed)
        self.assertIn('close_valve', self.calls)

    def test_midnight_reopens_closed_valve(self):
        self.plan.write({'closed': True})
        self.plan.start_day()
        self.assertFalse(self.plan.closed)
        self.assertIn('open_valve', self.calls)
        self.assertTrue(self.plan.baseline_pending)

    def test_leak_through_resends_close(self):
        self.plan.start_day()
        self.plan.process_reading(100.0)
        self.plan.process_reading(101.2)
        self.calls.clear()
        self.plan.process_reading(101.6)
        self.assertEqual(self.calls.count('close_valve'), 1)
        self.assertTrue(self.plan.event_ids.filtered(lambda e: e.event_type == 'leak_through'))

    def test_poll_catches_up_missed_midnight(self):
        self.plan.write({'day': '2000-01-01', 'closed': True})
        self.plan.poll()
        self.assertFalse(self.plan.closed)
        self.assertTrue(self.plan.baseline_pending)

    def test_stop_reopens_then_archives_on_confirmation(self):
        self.plan.write({'closed': True})
        self.plan.action_stop()
        self.assertTrue(self.plan.stopping)
        self.assertTrue(self.plan.active)
        self.assertIn('open_valve', self.calls)
        self.plan.process_reading(500.0)  # must not re-close while stopping
        self.assertNotIn('close_valve', self.calls)
        log = self.env['shabaka_water.device_command_log'].create(
            {'device_id': self.device.id, 'command': 'open_valve', 'state': 'confirmed'})
        self.plan.valve_command_id = log
        self.plan.on_command_result(log)
        self.assertFalse(self.plan.active)

    def test_stop_without_closed_valve_archives_now(self):
        self.plan.action_stop()
        self.assertFalse(self.plan.active)
        self.assertNotIn('open_valve', self.calls)

    def test_uplink_reading_closes_and_postpones_poll(self):
        self.plan.start_day()
        self.plan.process_reading(100.0, valve_status='00')
        self.plan.last_poll = '2000-01-01 00:00:00'
        self.plan.process_reading(101.0, valve_status='00')
        self.assertTrue(self.plan.closed)
        self.assertTrue(self.plan.last_poll.year > 2000)

    def test_uplink_valve_open_while_closed_resends_close(self):
        self.plan.start_day()
        self.plan.process_reading(100.0)
        self.plan.process_reading(101.0)
        self.plan.valve_command_time = '2000-01-01 00:00:00'
        self.calls.clear()
        self.plan.process_reading(101.0, valve_status='00')
        self.assertEqual(self.calls.count('close_valve'), 1)
