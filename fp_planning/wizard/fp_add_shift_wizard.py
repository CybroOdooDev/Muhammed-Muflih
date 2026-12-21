# Part of Food Processing ERP Suite. See LICENSE file for full copyright and licensing details.
from datetime import timedelta

import pytz

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError


class FpAddShiftWizard(models.TransientModel):
    _name = 'fp.add.shift.wizard'
    _description = 'Add Shifts Wizard'

    assign_to = fields.Selection([
        ('selected', 'Selected Employees'),
        ('all', 'All Eligible Employees'),
    ], string='Assign To', default='selected', required=True)
    employee_ids = fields.Many2many(
        'hr.employee',
        'fp_add_shift_wiz_employee_rel',
        'wizard_id',
        'employee_id',
        string='Employees',
        domain="[('fp_floor_eligible', '=', True), ('company_id', '=', company_id)]",
    )
    date_from = fields.Date(
        string='From Date',
        required=True,
        default=fields.Date.context_today,
    )
    date_to = fields.Date(
        string='To Date',
        required=True,
        default=fields.Date.context_today,
    )
    shift_id = fields.Many2one(
        'fp.work.shift',
        string='Shift',
        domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]",
        help="Leave empty to use each employee's Usual Shift from their Food Safety tab.",
    )
    role_id = fields.Many2one(
        'fp.plant.role',
        string='Plant Role',
        domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]",
        help="Leave empty to use each employee's Primary Plant Role from their Food Safety tab.",
    )
    note = fields.Char(string='Note')
    company_id = fields.Many2one(
        'res.company',
        required=True,
        default=lambda self: self.env.company,
    )

    @api.constrains('date_from', 'date_to')
    def _check_dates(self):
        for wiz in self:
            if wiz.date_to < wiz.date_from:
                raise ValidationError(self.env._("'To Date' must be on or after 'From Date'."))

    def action_create_shifts(self):
        self.ensure_one()
        if self.assign_to == 'all':
            employees = self.env['hr.employee'].search([
                ('company_id', '=', self.company_id.id),
                ('fp_floor_eligible', '=', True),
            ])
        else:
            employees = self.employee_ids

        if not employees:
            raise UserError(self.env._("Please select at least one eligible employee."))

        Roster = self.env['fp.shift.roster']
        tz = pytz.timezone(self.env.user.tz or 'UTC')
        created = 0
        skipped_overlap = 0
        skipped_no_shift = 0

        day_count = (self.date_to - self.date_from).days + 1
        for offset in range(day_count):
            day = self.date_from + timedelta(days=offset)
            for emp in employees:
                shift = self.shift_id or emp.fp_shift_id
                if not shift:
                    skipped_no_shift += 1
                    continue
                start_dt, end_dt = shift._fp_shift_window(day, tz=tz)
                overlap = Roster.search_count([
                    ('employee_id', '=', emp.id),
                    ('state', 'in', ('draft', 'published')),
                    ('date', '>=', day - timedelta(days=1)),
                    ('date', '<=', day + timedelta(days=1)),
                    ('start_datetime', '<', end_dt),
                    ('end_datetime', '>', start_dt),
                ])
                if overlap:
                    skipped_overlap += 1
                    continue
                role = self.role_id or emp.fp_plant_role_id
                Roster.create({
                    'employee_id': emp.id,
                    'date': day,
                    'shift_id': shift.id,
                    'role_id': role.id if role else False,
                    'state': 'draft',
                    'company_id': self.company_id.id,
                    'note': self.note,
                })
                created += 1

        parts = [self.env._("%s shift(s) created.", created)]
        if skipped_overlap:
            parts.append(self.env._("%s skipped (overlap).", skipped_overlap))
        if skipped_no_shift:
            parts.append(self.env._("%s skipped (no shift set).", skipped_no_shift))

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': self.env._("Shift Planning"),
                'message': ' '.join(parts),
                'type': 'success' if created else 'warning',
                'sticky': False,
                'next': {'type': 'ir.actions.act_window_close'},
            },
        }

