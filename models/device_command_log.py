from odoo import api, models


class DeviceCommandLog(models.Model):
    _inherit = 'shabaka_water.device_command_log'

    @api.model
    def confirm_for_device(self, device, action, valve_state=None):
        log = super().confirm_for_device(device, action, valve_state=valve_state)
        if log and action == 'METER_VALVE_RESPONSE':
            plan = self.env['shabaka_rationing.plan'].sudo().search([('device_id', '=', device.id)], limit=1)
            if plan:
                plan.on_command_result(log)
        return log
