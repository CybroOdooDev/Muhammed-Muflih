# Part of Food Processing ERP Suite. See LICENSE file for full copyright and licensing details.
from odoo import fields, models


class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    fp_plant_role_id = fields.Many2one(
        'fp.plant.role',
        string='Primary Plant Role',
        index=True,
        groups='hr.group_hr_user,fp_base.group_fp_user',
        help="Main shop-floor role this employee performs in the plant.",
    )
    fp_floor_eligible = fields.Boolean(
        string='Eligible for Floor Work',
        default=True,
        groups='hr.group_hr_user,fp_base.group_fp_user',
        help="Uncheck if the employee is temporarily restricted from food-handling floor work.",
    )


class HrEmployeePublic(models.Model):
    """Mirror non-sensitive plant role fields for users without HR rights."""
    _inherit = 'hr.employee.public'

    fp_plant_role_id = fields.Many2one('fp.plant.role', string='Primary Plant Role', readonly=True)
    fp_floor_eligible = fields.Boolean(string='Eligible for Floor Work', readonly=True)

