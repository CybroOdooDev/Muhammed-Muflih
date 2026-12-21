# Part of Food Processing ERP Suite. See LICENSE file for full copyright and licensing details.
from odoo import fields, models


class FpPlantRole(models.Model):
    """A shop-floor role in a food plant, for example Line Supervisor or Mixer Operator."""

    _name = 'fp.plant.role'
    _inherit = ['fp.audit.mixin']
    _description = 'Plant Role'
    _order = 'sequence, name, id'
    _check_company_auto = True
    _fp_audit_fields = ('name', 'code', 'active', 'note')

    name = fields.Char(string='Role Name', required=True, translate=True)
    code = fields.Char(string='Code', index=True)
    sequence = fields.Integer(default=10)
    color = fields.Integer(string='Color Index')
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        'res.company',
        index=True,
        default=lambda self: self.env.company,
        help="Leave empty to share this role across all companies.",
    )
    note = fields.Text(string='Description')
    employee_count = fields.Integer(
        string='Employees',
        compute='_compute_employee_count',
    )

    _name_company_uniq = models.Constraint(
        'unique(company_id, name)',
        "A plant role with this name already exists for this company.",
    )

    def _compute_employee_count(self):
        counts = dict(self.env['hr.employee'].sudo()._read_group(
            [('fp_plant_role_id', 'in', self.ids)],
            ['fp_plant_role_id'],
            ['__count'],
        ))
        for role in self:
            role.employee_count = counts.get(role, 0)

    def action_view_employees(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Employees - %s', self.name),
            'res_model': 'hr.employee',
            'view_mode': 'list,kanban,form',
            'domain': [('fp_plant_role_id', '=', self.id)],
            'context': {'default_fp_plant_role_id': self.id},
        }

