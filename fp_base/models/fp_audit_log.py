# Part of Food Processing ERP Suite. See LICENSE file for full copyright and licensing details.
from odoo import api, fields, models
from odoo.exceptions import UserError


class FpAuditLog(models.Model):
    _name = 'fp.audit.log'
    _description = 'Food Processing Audit Log'
    _order = 'id desc'
    _rec_name = 'res_model'

    kind = fields.Selection(
        [('change', 'Field change'), ('transition', 'State transition')],
        required=True, readonly=True,
    )
    res_model = fields.Char(string='Model', required=True, readonly=True, index=True)
    res_id = fields.Many2oneReference(
        string='Record', model_field='res_model', required=True, readonly=True, index=True,
    )
    record_name = fields.Char(readonly=True)
    field_name = fields.Char(string='Field', readonly=True)
    old_value = fields.Text(readonly=True)
    new_value = fields.Text(readonly=True)
    reason = fields.Text(readonly=True)
    user_id = fields.Many2one('res.users', string='User', required=True, readonly=True, index=True)
    company_id = fields.Many2one('res.company', required=True, readonly=True, index=True)
    event_date = fields.Datetime(required=True, readonly=True, default=fields.Datetime.now, index=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            vals.setdefault('user_id', self.env.user.id)
            vals.setdefault('company_id', self.env.company.id)
        return super().create(vals_list)

    def write(self, vals):
        raise UserError(self.env._("Audit records cannot be edited."))

    def unlink(self):
        raise UserError(self.env._("Audit records cannot be deleted."))
