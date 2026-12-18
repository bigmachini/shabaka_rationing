from odoo import api, models


class DeviceMeterReading(models.Model):
    _inherit = 'shabaka_water.device_meter_reading'

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        plans = self.env['shabaka_rationing.plan'].sudo()
        for rec in records:
            plan = plans.search([('device_id', '=', rec.device_id.id)], limit=1)
            if plan:
                plan.with_delay(channel='root.ration').process_reading(rec.cumulative_flow_rate)
        return records
