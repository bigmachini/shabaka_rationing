import logging
from datetime import timedelta

from odoo import api, fields, models

_logger = logging.getLogger(__name__)
PARAM = 'shabaka_rationing.'


class RationPlan(models.Model):
    _name = 'shabaka_rationing.plan'
    _description = 'Rationing Plan'
    _inherit = 'mail.thread'
    _rec_name = 'device_id'

    device_id = fields.Many2one('shabaka_water.device', string='Meter', required=True, index=True,
                                ondelete='cascade', tracking=True)
    partner_id = fields.Many2one(related='device_id.partner_id', string='Partner', store=True, readonly=True,
                                 index=True)
    limit = fields.Float(string='Daily Limit (m³)', digits=(8, 3), required=True, tracking=True)
    active = fields.Boolean(default=True)
    day = fields.Date(string='Baseline Day', readonly=True)
    baseline = fields.Float(digits=(8, 3), readonly=True)
    baseline_pending = fields.Boolean(readonly=True)
    closed = fields.Boolean(string='Closed by Rationing', readonly=True, tracking=True)
    valve_verified = fields.Boolean(string='Valve Confirmed', readonly=True)
    valve_command_id = fields.Many2one('shabaka_water.device_command_log', readonly=True)
    valve_command_time = fields.Datetime(readonly=True)
    closed_reading = fields.Float(digits=(8, 3), readonly=True)
    last_reading = fields.Float(digits=(8, 3), readonly=True)
    last_poll = fields.Datetime(readonly=True)
    baseline_requested = fields.Datetime(readonly=True)
    retry_count = fields.Integer(readonly=True)
    needs_attention = fields.Boolean(readonly=True, tracking=True)
    stopping = fields.Boolean(readonly=True, tracking=True,
                              help="Stop requested: waiting for the meter to confirm the valve is open.")
    consumed = fields.Float(compute='_compute_consumed', digits=(8, 3))
    event_ids = fields.One2many('shabaka_rationing.event', 'plan_id')

    _sql_constraints = [('device_unique', 'UNIQUE(device_id)', 'This meter is already enrolled in rationing.')]

    # ---------------------------------------------------------------- helpers
    @api.depends('last_reading', 'baseline', 'baseline_pending')
    def _compute_consumed(self):
        for rec in self:
            rec.consumed = 0.0 if rec.baseline_pending else max(rec.last_reading - rec.baseline, 0.0)

    def _param(self, key, default):
        return self.env['ir.config_parameter'].sudo().get_param(PARAM + key, default)

    def _log(self, event_type, message=None, reading=0.0):
        self.ensure_one()
        self.env['shabaka_rationing.event'].sudo().create({
            'plan_id': self.id, 'event_type': event_type, 'message': message, 'reading': reading})

    def _send_valve(self, command):
        """Send open/close; remember the command so its confirmation can be matched."""
        self.ensure_one()
        device = self.device_id
        try:
            getattr(device, command + '_valve')()
        except Exception as e:  # network / API failure: poll() will retry
            _logger.error("rationing %s %s failed: %s", command, device.name, e)
            self._log('error', f"{command}_valve failed: {e}")
            self.write({'valve_command_id': False, 'valve_verified': False,
                        'valve_command_time': fields.Datetime.now()})
            return False
        log = self.env['shabaka_water.device_command_log'].search(
            [('device_id', '=', device.id), ('command', '=', command + '_valve')], order='id desc', limit=1)
        self.write({'valve_command_id': log.id, 'valve_verified': False,
                    'valve_command_time': fields.Datetime.now()})
        return True

    def _request_reading(self):
        self.ensure_one()
        try:
            self.device_id.get_reading()
        except Exception as e:
            _logger.error("rationing get_reading %s failed: %s", self.device_id.name, e)
            self._log('error', f"get_reading failed: {e}")
            return False
        self.last_poll = fields.Datetime.now()
        return True

    # ---------------------------------------------------------- crons / jobs
    @api.model
    def cron_start_day(self):
        for plan in self.search([]):
            plan.with_delay(channel='root.ration').start_day()

    @api.model
    def cron_poll(self):
        for plan in self.search([]):
            plan.with_delay(channel='root.ration').poll()

    def start_day(self):
        """Midnight: reopen valves rationing closed, then take a fresh baseline reading."""
        for plan in self:
            wallet = self.env['shabaka_water.device_wallet'].search([('device_id', '=', plan.device_id.id)], limit=1)
            prepaid_empty = plan.device_id.device_mode == 'prepaid' and wallet and wallet.actual_balance < 0
            vals = {'day': fields.Date.context_today(plan), 'baseline_pending': True, 'baseline_requested':
                    fields.Datetime.now(), 'retry_count': 0, 'needs_attention': False, 'closed_reading': 0.0}
            if plan.closed and not prepaid_empty:
                plan._send_valve('open')
                vals['closed'] = False
                plan._log('opened', 'Midnight reopen')
            plan.write(vals)
            plan._log('day_started')
            plan._request_reading()

    def process_reading(self, value, valve_status=None):
        """Handle a cumulative reading from a polled response or a regular uplink.

        `valve_status` ('00' open / '01' closed / '11' abnormal) is only known for uplinks.
        """
        retry_delay = timedelta(minutes=int(self._param('retry_minutes', 10)))
        for plan in self:
            now = fields.Datetime.now()
            plan.write({'last_reading': value, 'last_poll': now})  # any reading postpones the next poll
            if plan.stopping:
                if valve_status == '00':
                    plan._finish_stop('Confirmed open by uplink')
                continue
            if plan.baseline_pending or value < plan.baseline:
                plan.write({'baseline': value, 'baseline_pending': False})
                plan._log('baseline', reading=value)
                continue
            if not plan.closed:
                if value - plan.baseline >= plan.limit:
                    plan.write({'closed': True, 'closed_reading': value, 'retry_count': 0})
                    plan._send_valve('close')
                    plan._log('closed', f"Consumed {value - plan.baseline:.3f} of {plan.limit:.3f} m³", value)
                continue
            tol = float(self._param('tolerance', 0.01))
            command_pending = plan.valve_command_time and plan.valve_command_time + retry_delay > now
            if plan.closed_reading and value - plan.closed_reading > tol:
                plan.closed_reading = value
                plan._log('leak_through', 'Water still flowing, re-sending close', value)
                plan._send_valve('close')
            elif valve_status == '00' and not command_pending:
                plan._log('valve_failed', 'Uplink reports valve open while rationing closed', value)
                plan._send_valve('close')
            elif valve_status == '01' and not plan.valve_verified:
                plan.write({'valve_verified': True, 'needs_attention': False})
                plan._log('verified_closed', 'Confirmed by uplink', value)

    def on_command_result(self, log):
        for plan in self:
            if log != plan.valve_command_id:
                continue
            if log.state == 'confirmed':
                plan.write({'valve_verified': True, 'needs_attention': False})
                plan._log('verified_closed' if log.command == 'close_valve' else 'verified_open')
                if plan.stopping and log.command == 'open_valve':
                    plan._finish_stop('Valve confirmed open')
            elif log.state == 'failed':
                plan._log('valve_failed', log.error_message)

    def _retry_unverified(self, now, retry_delay, max_retries):
        """Re-send a valve command the meter has not confirmed (up to max_retries, then flag the plan)."""
        self.ensure_one()
        plan = self
        unverified = not plan.valve_verified and plan.valve_command_time \
            and plan.valve_command_time + retry_delay <= now
        if unverified and not plan.needs_attention:
            if plan.retry_count >= max_retries:
                plan.needs_attention = True
                plan._log('unverified', 'Valve not confirmed after retries')
            else:
                command = 'close' if plan.closed else 'open'
                plan.retry_count += 1
                plan._log('retry', f'Re-sending {command}')
                plan._send_valve(command)

    def poll(self):
        now = fields.Datetime.now()
        retry_delay = timedelta(minutes=int(self._param('retry_minutes', 10)))
        max_retries = int(self._param('max_retries', 3))
        interval = timedelta(hours=float(self._param('poll_hours', 3.0)))
        for plan in self:
            if plan.stopping:  # only make sure the valve gets reopened
                plan._retry_unverified(now, retry_delay, max_retries)
                continue
            if plan.day != fields.Date.context_today(plan):
                plan.start_day()
                continue
            plan._retry_unverified(now, retry_delay, max_retries)
            waiting_baseline = plan.baseline_pending and (plan.baseline_requested or now) + interval <= now
            due = not plan.last_poll or plan.last_poll + interval <= now
            if waiting_baseline or (not plan.baseline_pending and due):
                plan._request_reading()

    # ------------------------------------------------------------ stopping
    def action_stop(self):
        """Stop rationing: reopen the valve if rationing closed it, archive once the meter confirms."""
        for plan in self.filtered(lambda p: p.active and not p.stopping):
            if not plan.closed:
                plan._finish_stop('Not closed by rationing')
                continue
            plan.write({'closed': False, 'stopping': True, 'retry_count': 0, 'needs_attention': False})
            plan._log('stopping', 'Reopening valve before archiving')
            plan._send_valve('open')

    def _finish_stop(self, message):
        self.ensure_one()
        self._log('stopped', message)
        self.write({'stopping': False, 'closed': False, 'needs_attention': False, 'active': False})

    def unlink(self):
        for plan in self.filtered('closed'):
            plan._send_valve('open')
        return super().unlink()

    def write(self, vals):
        if vals.get('active') is False:
            for plan in self.filtered('closed'):
                plan._send_valve('open')
            vals = dict(vals, closed=False)
        return super().write(vals)
