from odoo import fields, models


class RationEnrollWizard(models.TransientModel):
    _name = 'shabaka_rationing.enroll_wizard'
    _description = 'Enrol Meters in Rationing'

    device_ids = fields.Many2many('shabaka_water.device', string='Meters',
                                  default=lambda self: self.env.context.get('active_ids', []))
    limit = fields.Float(string='Daily Limit (m³)', digits=(8, 3), required=True)

    def action_enroll(self):
        Plan = self.env['shabaka_rationing.plan'].with_context(active_test=False)
        for device in self.device_ids:
            plan = Plan.search([('device_id', '=', device.id)], limit=1)
            if plan:
                plan.write({'limit': self.limit, 'active': True})
            else:
                plan = Plan.create({'device_id': device.id, 'limit': self.limit})
                plan._log('enrolled', f'Limit {self.limit:.3f} m³/day')
            if not plan.day:
                plan.with_delay(channel='root.ration').start_day()
        return {'type': 'ir.actions.act_window_close'}

    def action_remove(self):
        plans = self.env['shabaka_rationing.plan'].search([('device_id', 'in', self.device_ids.ids)])
        plans.action_stop()  # reopens closed valves, then archives (plans are never deleted)
        return {'type': 'ir.actions.act_window_close'}
