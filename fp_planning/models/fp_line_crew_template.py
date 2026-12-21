# Part of Food Processing ERP Suite. See LICENSE file for full copyright and licensing details.
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class FpLineCrewTemplate(models.Model):
    """Standard headcount and plant roles required to run one production line."""

    _name = 'fp.line.crew.template'
    _description = 'Line Crew Template'
    _order = 'line_id, id'
    _check_company_auto = True

    name = fields.Char(compute='_compute_name', store=True)
    line_id = fields.Many2one(
        'fp.production.line',
        string='Production Line',
        required=True,
        index=True,
        check_company=True,
        ondelete='cascade',
    )
    plant_id = fields.Many2one(related='line_id.plant_id', string='Plant', store=True)
    company_id = fields.Many2one(
        'res.company',
        related='line_id.company_id',
        store=True,
        index=True,
    )
    line_ids = fields.One2many(
        'fp.line.crew.template.line',
        'template_id',
        string='Required Roles',
        copy=True,
    )
    total_required = fields.Integer(
        string='Required Headcount',
        compute='_compute_total_required',
        store=True,
    )
    active = fields.Boolean(default=True)
    note = fields.Text(string='Notes')

    _line_uniq = models.Constraint(
        'unique(line_id)',
        "A crew template already exists for this production line.",
    )

    @api.depends('line_id.name')
    def _compute_name(self):
        for rec in self:
            rec.name = f"{rec.line_id.name} Crew" if rec.line_id else self.env._("Crew Template")

    @api.depends('line_ids.required_count')
    def _compute_total_required(self):
        for rec in self:
            rec.total_required = sum(rec.line_ids.mapped('required_count'))


class FpLineCrewTemplateLine(models.Model):
    _name = 'fp.line.crew.template.line'
    _description = 'Line Crew Template Role'
    _order = 'role_id, id'

    template_id = fields.Many2one(
        'fp.line.crew.template',
        required=True,
        ondelete='cascade',
    )
    role_id = fields.Many2one(
        'fp.plant.role',
        string='Plant Role',
        required=True,
    )
    required_count = fields.Integer(
        string='Required Workers',
        default=1,
        required=True,
    )

    _template_role_uniq = models.Constraint(
        'unique(template_id, role_id)',
        "This plant role is already listed in the crew template.",
    )

    @api.constrains('required_count')
    def _check_required_count(self):
        for line in self:
            if line.required_count <= 0:
                raise ValidationError(self.env._("Required workers must be at least 1."))

