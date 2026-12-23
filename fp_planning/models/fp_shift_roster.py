# Part of Food Processing ERP Suite. See LICENSE file for full copyright and licensing details.
from datetime import timedelta

import pytz

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError


class FpShiftRoster(models.Model):
    """Weekly shift schedule: one employee, one date, one shift, one role."""

    _name = 'fp.shift.roster'
    _inherit = ['mail.thread', 'fp.audit.mixin']
    _description = 'Shift Roster'
    _order = 'date desc, shift_id, employee_id, id'
    _check_company_auto = True
    _fp_audit_fields = ('employee_id', 'date', 'shift_id', 'role_id', 'state', 'hours', 'note')

    name = fields.Char(compute='_compute_name', store=True)
    employee_id = fields.Many2one(
        'hr.employee',
        string='Employee',
        required=True,
        index=True,
        tracking=True,
        check_company=True,
    )
    date = fields.Date(
        string='Date',
        required=True,
        default=fields.Date.context_today,
        index=True,
        tracking=True,
    )
    shift_id = fields.Many2one(
        'fp.work.shift',
        string='Shift',
        required=True,
        index=True,
        tracking=True,
        domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]",
    )
    role_id = fields.Many2one(
        'fp.plant.role',
        string='Plant Role',
        index=True,
        tracking=True,
        domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]",
    )
    color = fields.Integer(related='role_id.color', string='Color')
    start_datetime = fields.Datetime(compute='_compute_window', store=True, index=True)
    end_datetime = fields.Datetime(compute='_compute_window', store=True)
    hours = fields.Float(
        string='Hours',
        compute='_compute_hours',
        store=True,
        help="Auto-filled from shift duration for Draft/Published shifts; 0 for Leave.",
    )
    state = fields.Selection([
        ('draft', 'Draft'),
        ('published', 'Published'),
        ('leave', 'Leave'),
    ], string='Status', default='draft', required=True, index=True, tracking=True)
    leave_reason = fields.Text(
        string='Leave Reason',
        tracking=True,
        help="Reason entered when this shift was marked as Leave.",
    )
    hr_leave_id = fields.Many2one(
        'hr.leave',
        string='Time Off Request',
        readonly=True,
        ondelete='set null',
        copy=False,
        help="Linked Time Off request when this shift was automatically marked as Leave.",
    )
    company_id = fields.Many2one(
        'res.company',
        required=True,
        index=True,
        default=lambda self: self.env.company,
    )
    cert_warning = fields.Text(
        string='Certification Warning',
        compute='_compute_cert_warning',
    )
    note = fields.Char(string='Note')

    @api.depends('employee_id.name', 'date', 'shift_id.name', 'state')
    def _compute_name(self):
        for rec in self:
            emp = rec.employee_id.name or ''
            day = rec.date or ''
            if rec.state == 'leave':
                rec.name = f"{emp} - {day} (Leave)"
            else:
                shift = rec.shift_id.name or ''
                rec.name = f"{emp} - {day} ({shift})"

    @api.depends('date', 'shift_id', 'shift_id.start_time', 'shift_id.end_time', 'shift_id.net_hours')
    def _compute_window(self):
        tz = pytz.timezone(self.env.user.tz or 'UTC')
        for rec in self:
            if rec.date and rec.shift_id:
                start_dt, end_dt = rec.shift_id._fp_shift_window(rec.date, tz=tz)
                rec.start_datetime = start_dt
                rec.end_datetime = end_dt
            else:
                rec.start_datetime = False
                rec.end_datetime = False

    @api.depends('state', 'shift_id.net_hours')
    def _compute_hours(self):
        for rec in self:
            if rec.state in ('draft', 'published') and rec.shift_id:
                rec.hours = rec.shift_id.net_hours
            else:
                rec.hours = 0.0

    @api.depends('employee_id', 'role_id', 'date', 'state', 'role_id.required_certification_ids')
    def _compute_cert_warning(self):
        for rec in self:
            if rec.state not in ('draft', 'published') or not (rec.employee_id and rec.role_id):
                rec.cert_warning = False
                continue
            issues = rec.role_id._fp_check_employee_certs(rec.employee_id, rec.date)
            if issues:
                details = ', '.join(
                    self.env._("%(cert)s (%(status)s)", cert=name, status=status.title())
                    for name, status in issues
                )
                rec.cert_warning = self.env._(
                    "Certification issue for %(role)s on %(date)s: %(details)s.",
                    role=rec.role_id.display_name,
                    date=rec.date,
                    details=details,
                )
            else:
                rec.cert_warning = False

    @api.onchange('employee_id')
    def _onchange_employee_id(self):
        if self.employee_id:
            if self.employee_id.fp_shift_id:
                self.shift_id = self.employee_id.fp_shift_id
            if self.employee_id.fp_plant_role_id:
                self.role_id = self.employee_id.fp_plant_role_id

    @api.constrains('employee_id', 'state')
    def _check_floor_eligible(self):
        for rec in self:
            if rec.state in ('draft', 'published') and not rec.employee_id.fp_floor_eligible:
                raise ValidationError(self.env._(
                    "%(employee)s is not eligible for floor work. "
                    "Enable 'Eligible for Floor Work' on the employee's Planning / Food Safety tab or mark them Leave.",
                    employee=rec.employee_id.display_name,
                ))

    @api.constrains('employee_id', 'date', 'shift_id', 'state', 'start_datetime', 'end_datetime')
    def _check_no_overlap(self):
        active_recs = self.filtered(
            lambda r: r.state in ('draft', 'published') and r.start_datetime and r.end_datetime
        )
        for rec in active_recs:
            # Check nearby days (handles overnight shifts crossing midnight)
            overlap = self.search([
                ('id', '!=', rec.id),
                ('employee_id', '=', rec.employee_id.id),
                ('state', 'in', ('draft', 'published')),
                ('date', '>=', rec.date - timedelta(days=1)),
                ('date', '<=', rec.date + timedelta(days=1)),
                ('start_datetime', '<', rec.end_datetime),
                ('end_datetime', '>', rec.start_datetime),
            ], limit=1)
            if overlap:
                raise ValidationError(self.env._(
                    "Overlapping shift for %(employee)s: %(shift1)s on %(date1)s overlaps "
                    "with %(shift2)s on %(date2)s.",
                    employee=rec.employee_id.display_name,
                    shift1=rec.shift_id.display_name,
                    date1=rec.date,
                    shift2=overlap.shift_id.display_name,
                    date2=overlap.date,
                ))

    def action_publish(self):
        drafts = self.filtered(lambda r: r.state == 'draft')
        if not drafts:
            raise UserError(self.env._("Select at least one Draft roster entry to publish."))
        drafts.write({'state': 'published'})

    def action_set_draft(self):
        self.write({'state': 'draft', 'leave_reason': False, 'hr_leave_id': False})

    def action_open_leave_wizard(self):
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Mark as Leave'),
            'res_model': 'fp.shift.leave.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_roster_ids': [(6, 0, self.ids)],
            },
        }

    @api.model
    def action_publish_range(self, date_from, date_to):
        """Publish all Draft roster entries within the given date range."""
        if not (
            self.env.user.has_group('fp_planning.group_fp_planning_supervisor')
            or self.env.user.has_group('fp_base.group_fp_manager')
            or self.env.user.has_group('base.group_system')
        ):
            raise UserError(self.env._("Only Shift Supervisors or Managers can publish shifts."))
        drafts = self.search([
            ('company_id', '=', self.env.company.id),
            ('date', '>=', date_from),
            ('date', '<=', date_to),
            ('state', '=', 'draft'),
        ])
        count = len(drafts)
        if count:
            drafts.write({'state': 'published'})
        return count

