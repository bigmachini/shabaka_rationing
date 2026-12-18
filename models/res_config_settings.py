from odoo import fields, models


class RationConfigSettings(models.TransientModel):
    _name = 'shabaka_rationing.config.settings'
    _inherit = 'res.config.settings'
    _description = 'Rationing Settings'

    ration_poll_hours = fields.Float(string='Poll Interval (hours)', default=3.0,
                                     config_parameter='shabaka_rationing.poll_hours',
                                     help="How often a meter's reading is requested while it is being monitored.")
    ration_tolerance = fields.Float(string='Closed-valve Tolerance (m³)', default=0.01, digits=(8, 3),
                                    config_parameter='shabaka_rationing.tolerance',
                                    help="Flow beyond this after the valve was closed means it did not close.")
    ration_retry_minutes = fields.Integer(string='Valve Retry Delay (min)', default=10,
                                          config_parameter='shabaka_rationing.retry_minutes')
    ration_max_retries = fields.Integer(string='Max Valve Retries', default=3,
                                        config_parameter='shabaka_rationing.max_retries')
