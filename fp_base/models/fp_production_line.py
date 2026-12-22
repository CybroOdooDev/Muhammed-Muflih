# Part of Food Processing ERP Suite. See LICENSE file for full copyright and licensing details.
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class FpProductionLine(models.Model):
    """A production line inside a production area of a plant, for example Line 1 in the Mixing area."""

    _name = 'fp.production.line'
    _inherit = ['fp.audit.mixin']
    _description = 'Production Line'
    _order = 'plant_id, area_id, name'
    _check_company_auto = True
    _fp_audit_fields = ('name', 'code', 'plant_id', 'area_id', 'active', 'note')

    name = fields.Char('Line', required=True, help="For example Line 1 or Conveyor A.")
    code = fields.Char(
        compute='_compute_code', store=True, readonly=True, index=True,
        help="Made when the line is saved: plant code, area and line name in capitals, "
             "for example WH/MIXING/LINE 1. It follows the area and the name.")
    company_id = fields.Many2one('res.company', required=True, index=True, default=lambda s: s.env.company)
    plant_id = fields.Many2one(
        'stock.warehouse', string='Plant', required=True, index=True, check_company=True,
        domain="[('company_id', '=', company_id)]",
        default=lambda self: self.env['stock.warehouse'].search(
            [('company_id', '=', self.env.company.id)], limit=1),
        help="Starts with the first plant of the company; every plant of the company can be chosen. "
             "Choosing a plant lists only its areas.")
    area_id = fields.Many2one(
        'fp.production.area', string='Production Area', required=True, index=True, check_company=True,
        domain="[('company_id', '=', company_id)] + ([('plant_id', '=', plant_id)] if plant_id else [])")
    active = fields.Boolean(default=True)
    note = fields.Text()

    _name_area_uniq = models.Constraint(
        'unique(area_id, name)', "This production area already has a line with this name.")

    @api.model_create_multi
    def create(self, vals_list):
        """An area given without a plant brings its own plant, not the default one."""
        for vals in vals_list:
            if vals.get('area_id') and not vals.get('plant_id'):
                vals['plant_id'] = self.env['fp.production.area'].browse(vals['area_id']).plant_id.id
        return super().create(vals_list)

    @api.onchange('area_id')
    def _onchange_area_id(self):
        """Choosing an area fills its plant."""
        if self.area_id:
            self.plant_id = self.area_id.plant_id

    @api.onchange('plant_id')
    def _onchange_plant_id(self):
        """Forget the area when it does not belong to the chosen plant."""
        if self.area_id and self.plant_id and self.area_id.plant_id != self.plant_id:
            self.area_id = False

    @api.constrains('plant_id', 'area_id')
    def _check_area_in_plant(self):
        for line in self:
            if line.plant_id and line.area_id.plant_id != line.plant_id:
                raise ValidationError(self.env._(
                    "Production area %(area)s does not belong to plant %(plant)s.",
                    area=line.area_id.display_name, plant=line.plant_id.display_name))

    @api.depends('name', 'area_id.code')
    def _compute_code(self):
        """Plant code / area / line name, in capitals. A new record shows 'New' until it is saved."""
        for line in self:
            if not line.id:
                line.code = 'New'
                continue
            name = (line.name or '').strip()
            code = "%s/%s" % (line.area_id.code, name) if line.area_id.code and name else name
            line.code = code.upper()

    @api.depends('code', 'name')
    def _compute_display_name(self):
        for line in self:
            line.display_name = line.code or line.name or ''

    @api.constrains('name', 'area_id')
    def _check_name_unique_in_area(self):
        """A line name can be used only once in an area, whatever its capitals or spaces."""
        for line in self:
            name = (line.name or '').strip().lower()
            same = self.with_context(active_test=False).search([
                ('area_id', '=', line.area_id.id), ('id', '!=', line.id)]).filtered(
                lambda other: (other.name or '').strip().lower() == name)
            if same:
                raise ValidationError(self.env._(
                    "Production area %(area)s already has a line called %(line)s.",
                    area=line.area_id.display_name, line=same[0].name))
