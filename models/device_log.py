from odoo import api, models


class DeviceLog(models.Model):
    _inherit = 'shabaka_water.device_log'

    @api.model_create_multi
    def create(self, vals_list):
        """A regular uplink is a reading too: feed it to the rationing plan like a polled reading."""
        logs = super().create(vals_list)
        plans = self.env['shabaka_rationing.plan'].sudo()
        for log in logs:
            plan = plans.search([('device_id', '=', log.device_id.id)], limit=1)
            if plan:
                plan.with_delay(channel='root.ration').process_reading(
                    log.forward_cumulative_flow_rate, valve_status=log.valve_status)
        return logs
