from odoo import fields, models

EVENT_TYPES = [
    ('enrolled', 'Enrolled'), ('day_started', 'Day Started'), ('baseline', 'Baseline Set'),
    ('closed', 'Valve Closed (limit reached)'), ('opened', 'Valve Reopened'),
    ('verified_closed', 'Close Verified'), ('verified_open', 'Open Verified'),
    ('valve_failed', 'Valve Command Failed'), ('retry', 'Command Re-sent'),
    ('leak_through', 'Water Flowing While Closed'), ('unverified', 'Valve Not Verified'),
    ('stopping', 'Stopping'), ('stopped', 'Rationing Stopped'),
    ('error', 'Error'),
]


class RationEvent(models.Model):
    _name = 'shabaka_rationing.event'
    _description = 'Rationing Event'
    _order = 'timestamp desc, id desc'

    plan_id = fields.Many2one('shabaka_rationing.plan', required=True, ondelete='cascade', index=True)
    device_id = fields.Many2one(related='plan_id.device_id', store=True, index=True)
    partner_id = fields.Many2one(related='plan_id.partner_id', store=True, string='Partner')
    timestamp = fields.Datetime(default=fields.Datetime.now, required=True)
    event_type = fields.Selection(EVENT_TYPES, required=True)
    reading = fields.Float(digits=(8, 3))
    message = fields.Char()
