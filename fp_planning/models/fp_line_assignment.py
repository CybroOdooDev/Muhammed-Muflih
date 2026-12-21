# Part of Food Processing ERP Suite. See LICENSE file for full copyright and licensing details.
from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError


class FpLineAssignment(models.Model):
    """Daily/shift crew assigned to run a specific production line."""

    _name = 'fp.line.assignment'
    _inherit = ['mail.thread', 'fp.audit.mixin']
    _description = 'Crew to Line Assignment'
    _order = 'date desc, shift_id, line_id, id'
    _check_company_auto = True
    _fp_audit_fields = ('date', 'shift_id', 'line_id', 'state', 'assigned_count', 'required_count', 'note')

    name = fields.Char(compute='_compute_name', store=True)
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
    line_id = fields.Many2one(
        'fp.production.line',
        string='Production Line',
        required=True,
        index=True,
        tracking=True,
        check_company=True,
    )
    plant_id = fields.Many2one(related='line_id.plant_id', string='Plant', store=True)
    area_id = fields.Many2one(related='line_id.area_id', string='Production Area', store=True)
    company_id = fields.Many2one(
        'res.company',
        required=True,
        index=True,
        default=lambda self: self.env.company,
    )
    template_id = fields.Many2one(
        'fp.line.crew.template',
        string='Crew Template',
        compute='_compute_template',
        store=True,
    )
    required_count = fields.Integer(
        string='Required',
        compute='_compute_headcount',
        store=True,
    )
    assigned_count = fields.Integer(
        string='Assigned',
        compute='_compute_headcount',
        store=True,
    )
    headcount_status = fields.Char(
        string='Headcount',
        compute='_compute_headcount',
        store=True,
    )
    is_understaffed = fields.Boolean(
        string='Understaffed',
        compute='_compute_headcount',
        store=True,
    )
    crew_ids = fields.One2many(
        'fp.line.assignment.line',
        'assignment_id',
        string='Assigned Crew',
        copy=True,
    )
    warning_message = fields.Text(
        string='Warnings',
        compute='_compute_warning_message',
    )
    state = fields.Selection([
        ('draft', 'Draft'),
        ('confirmed', 'Confirmed'),
        ('done', 'Done'),
    ], string='Status', default='draft', required=True, index=True, tracking=True)
    note = fields.Text(string='Notes')

    _line_date_shift_uniq = models.Constraint(
        'unique(line_id, date, shift_id, company_id)',
        "A crew assignment already exists for this production line, date, and shift.",
    )

    @api.depends('line_id.name', 'date', 'shift_id.name')
    def _compute_name(self):
        for rec in self:
            line = rec.line_id.name or ''
            day = rec.date or ''
            shift = rec.shift_id.name or ''
            rec.name = f"{line} - {day} ({shift})" if (line or day or shift) else self.env._("New Assignment")

    @api.depends('line_id')
    def _compute_template(self):
        Template = self.env['fp.line.crew.template']
        templates = Template.search([('line_id', 'in', self.line_id.ids), ('active', '=', True)])
        by_line = {t.line_id.id: t for t in templates}
        for rec in self:
            rec.template_id = by_line.get(rec.line_id.id, False)

    @api.depends('template_id.total_required', 'crew_ids')
    def _compute_headcount(self):
        for rec in self:
            req = rec.template_id.total_required if rec.template_id else 0
            assigned = len(rec.crew_ids)
            rec.required_count = req
            rec.assigned_count = assigned
            rec.headcount_status = f"{assigned} / {req}" if req else str(assigned)
            rec.is_understaffed = bool(req and assigned < req)

    @api.depends('crew_ids.role_id', 'crew_ids.roster_state', 'template_id.line_ids.role_id',
                 'template_id.line_ids.required_count', 'assigned_count', 'required_count')
    def _compute_warning_message(self):
        for rec in self:
            warnings = []
            # Unscheduled workers (warning, not a hard block)
            not_scheduled = rec.crew_ids.filtered(lambda l: l.roster_state == 'not_scheduled')
            if not_scheduled:
                names = ', '.join(not_scheduled.mapped('employee_id.name'))
                warnings.append(self.env._(
                    "Not scheduled in Shift Planning for this date/shift: %s.", names
                ))
            # Missing roles from crew template
            if rec.template_id:
                assigned_by_role = {}
                for member in rec.crew_ids:
                    if member.role_id:
                        assigned_by_role[member.role_id.id] = assigned_by_role.get(member.role_id.id, 0) + 1
                missing = []
                for req in rec.template_id.line_ids:
                    have = assigned_by_role.get(req.role_id.id, 0)
                    if have < req.required_count:
                        missing.append(f"{req.role_id.name} ({have}/{req.required_count})")
                if missing:
                    warnings.append(self.env._("Missing required roles: %s.", ', '.join(missing)))
            elif rec.is_understaffed:
                warnings.append(self.env._(
                    "Understaffed: %(assigned)s of %(required)s required workers assigned.",
                    assigned=rec.assigned_count,
                    required=rec.required_count,
                ))
            rec.warning_message = '\n'.join(warnings) if warnings else False

    def action_load_from_roster(self):
        """Add workers scheduled in Shift Planning for this date, shift, and default line."""
        self.ensure_one()
        if self.state != 'draft':
            raise UserError(self.env._("You can only load workers while the assignment is in Draft."))
        rosters = self.env['fp.shift.roster'].search([
            ('company_id', '=', self.company_id.id),
            ('date', '=', self.date),
            ('shift_id', '=', self.shift_id.id),
            ('state', 'in', ('draft', 'published')),
            ('employee_id.fp_production_line_id', '=', self.line_id.id),
            ('employee_id.fp_floor_eligible', '=', True),
        ])
        existing_emp_ids = set(self.crew_ids.mapped('employee_id').ids)
        busy_other_ids = set(self.env['fp.line.assignment.line'].search([
            ('assignment_id', '!=', self.id),
            ('date', '=', self.date),
            ('shift_id', '=', self.shift_id.id),
            ('employee_id', 'in', rosters.mapped('employee_id').ids),
        ]).mapped('employee_id').ids)
        vals = []
        for r in rosters:
            if r.employee_id.id in existing_emp_ids or r.employee_id.id in busy_other_ids:
                continue
            vals.append({
                'assignment_id': self.id,
                'employee_id': r.employee_id.id,
                'role_id': (r.role_id or r.employee_id.fp_plant_role_id).id or False,
            })
            existing_emp_ids.add(r.employee_id.id)
        if not vals:
            raise UserError(self.env._(
                "No available rostered workers found with default line %s for this date and shift.",
                self.line_id.display_name,
            ))
        self.env['fp.line.assignment.line'].create(vals)
        return True

    def action_confirm(self):
        for rec in self:
            if not rec.crew_ids:
                raise UserError(self.env._("Add at least one employee to the crew before confirming."))
        self.write({'state': 'confirmed'})

    def action_done(self):
        self.filtered(lambda r: r.state == 'confirmed').write({'state': 'done'})

    def action_set_draft(self):
        self.write({'state': 'draft'})


class FpLineAssignmentLine(models.Model):
    _name = 'fp.line.assignment.line'
    _description = 'Crew Assignment Worker'
    _order = 'role_id, employee_id, id'

    assignment_id = fields.Many2one(
        'fp.line.assignment',
        required=True,
        ondelete='cascade',
    )
    date = fields.Date(related='assignment_id.date', store=True, index=True)
    shift_id = fields.Many2one(related='assignment_id.shift_id', store=True, index=True)
    line_id = fields.Many2one(related='assignment_id.line_id', store=True, index=True)
    assignment_state = fields.Selection(related='assignment_id.state', store=True)
    company_id = fields.Many2one(related='assignment_id.company_id', store=True)
    employee_id = fields.Many2one(
        'hr.employee',
        string='Employee',
        required=True,
        check_company=True,
    )
    role_id = fields.Many2one(
        'fp.plant.role',
        string='Plant Role',
    )
    roster_state = fields.Selection([
        ('published', 'Published'),
        ('draft', 'Draft'),
        ('day_off', 'Day Off'),
        ('leave', 'Leave'),
        ('not_scheduled', 'Not Scheduled'),
    ], string='Shift Status', compute='_compute_roster_state')
    note = fields.Char(string='Note')

    _assignment_employee_uniq = models.Constraint(
        'unique(assignment_id, employee_id)',
        "This employee is already assigned to this crew.",
    )

    @api.depends('employee_id', 'date', 'shift_id', 'company_id')
    def _compute_roster_state(self):
        Roster = self.env['fp.shift.roster']
        for rec in self:
            if not (rec.employee_id and rec.date and rec.shift_id):
                rec.roster_state = 'not_scheduled'
                continue
            entry = Roster.search([
                ('employee_id', '=', rec.employee_id.id),
                ('date', '=', rec.date),
                ('shift_id', '=', rec.shift_id.id),
                ('company_id', '=', rec.company_id.id),
            ], limit=1)
            rec.roster_state = entry.state if entry else 'not_scheduled'

    @api.onchange('employee_id')
    def _onchange_employee_id(self):
        if not self.employee_id:
            return
        entry = False
        if self.date and self.shift_id:
            entry = self.env['fp.shift.roster'].search([
                ('employee_id', '=', self.employee_id.id),
                ('date', '=', self.date),
                ('shift_id', '=', self.shift_id.id),
                ('company_id', '=', self.company_id.id),
            ], limit=1)
        if entry and entry.role_id:
            self.role_id = entry.role_id
        elif self.employee_id.fp_plant_role_id:
            self.role_id = self.employee_id.fp_plant_role_id

    @api.constrains('employee_id', 'date', 'shift_id')
    def _check_employee_eligible_and_available(self):
        Roster = self.env['fp.shift.roster']
        for rec in self:
            if not rec.employee_id.fp_floor_eligible:
                raise ValidationError(self.env._(
                    "%(employee)s is not eligible for floor work.",
                    employee=rec.employee_id.display_name,
                ))
            # Block if marked Day Off or Leave on this date & shift
            off_entry = Roster.search([
                ('employee_id', '=', rec.employee_id.id),
                ('date', '=', rec.date),
                ('shift_id', '=', rec.shift_id.id),
                ('company_id', '=', rec.company_id.id),
                ('state', 'in', ('day_off', 'leave')),
            ], limit=1)
            if off_entry:
                label = dict(Roster._fields['state'].selection).get(off_entry.state, off_entry.state)
                raise ValidationError(self.env._(
                    "%(employee)s is marked as '%(status)s' on %(date)s (%(shift)s) and cannot be assigned to a line.",
                    employee=rec.employee_id.display_name,
                    status=label,
                    date=rec.date,
                    shift=rec.shift_id.display_name,
                ))
            # Block double-booking on another production line for the same date & shift
            other = self.search([
                ('id', '!=', rec.id),
                ('employee_id', '=', rec.employee_id.id),
                ('date', '=', rec.date),
                ('shift_id', '=', rec.shift_id.id),
                ('company_id', '=', rec.company_id.id),
            ], limit=1)
            if other:
                raise ValidationError(self.env._(
                    "%(employee)s is already assigned to %(line)s on %(date)s (%(shift)s).",
                    employee=rec.employee_id.display_name,
                    line=other.line_id.display_name,
                    date=rec.date,
                    shift=rec.shift_id.display_name,
                ))

