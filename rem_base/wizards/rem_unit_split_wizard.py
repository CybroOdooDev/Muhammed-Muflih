# -*- coding: utf-8 -*-
##############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Technologies (odoo@cybrosys.com)
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
##############################################################################

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError


class RemUnitSplitWizard(models.TransientModel):
    _name = 'rem.unit.split.wizard'
    _description = 'Split Unit Wizard'

    unit_id = fields.Many2one('rem.unit', string='Parent Unit', required=True)
    building_id = fields.Many2one('rem.building', related='unit_id.building_id', readonly=True)
    floor_id = fields.Many2one('rem.floor', related='unit_id.floor_id', readonly=True)
    parent_total_area = fields.Float(string='Parent Total Area', related='unit_id.total_area', readonly=True)
    line_ids = fields.One2many('rem.unit.split.line', 'wizard_id', string='Child Units')
    sum_child_area = fields.Float(string='Total Split Area', compute='_compute_sum_child_area')

    @api.depends('line_ids.total_area')
    def _compute_sum_child_area(self):
        for rec in self:
            rec.sum_child_area = sum(rec.line_ids.mapped('total_area'))

    def action_split(self):
        self.ensure_one()
        parent = self.unit_id

        if parent._rem_has_active_contract():
            raise UserError(self.env._("Cannot split unit '%s' because it is associated with an active contract.", parent.display_name))

        if len(self.line_ids) < 2:
            raise UserError(self.env._("You must split the unit into at least 2 child units."))

        if abs(self.sum_child_area - parent.total_area) > 0.01:
            raise ValidationError(
                self.env._(
                    "The sum of child unit areas (%(child_area).2f) must exactly match the parent unit total area (%(parent_area).2f).",
                    child_area=self.sum_child_area,
                    parent_area=parent.total_area,
                )
            )

        child_units = self.env['rem.unit']
        for line in self.line_ids:
            child_vals = {
                'name': line.name,
                'building_id': parent.building_id.id,
                'floor_id': parent.floor_id.id if parent.floor_id else False,
                'unit_type_id': line.unit_type_id.id if line.unit_type_id else parent.unit_type_id.id,
                'usage': line.usage or parent.usage,
                'bedrooms': line.bedrooms,
                'bathrooms': line.bathrooms,
                'internal_area': line.internal_area,
                'balcony_area': line.balcony_area,
                'area_uom_id': parent.area_uom_id.id if parent.area_uom_id else False,
                'ownership_type': parent.ownership_type,
                'parent_unit_id': parent.id,
                'list_sale_price': line.list_sale_price,
                'list_rent_annual': line.list_rent_annual,
            }
            child = self.env['rem.unit'].create(child_vals)
            child_units |= child

        # Archive parent unit and log message
        parent.write({'active': False})
        child_names = ", ".join(child_units.mapped('name'))
        parent.message_post(
            body=self.env._("Unit was split into child units: %s. Parent unit has been archived.", child_names)
        )

        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Split Units'),
            'res_model': 'rem.unit',
            'view_mode': 'list,form',
            'domain': [('id', 'in', child_units.ids)],
        }


class RemUnitSplitLine(models.TransientModel):
    _name = 'rem.unit.split.line'
    _description = 'Split Unit Line'

    wizard_id = fields.Many2one('rem.unit.split.wizard', required=True, ondelete='cascade')
    name = fields.Char(string='Unit Number', required=True)
    usage = fields.Selection([
        ('residential', 'Residential'),
        ('office', 'Office'),
        ('retail', 'Retail'),
        ('industrial', 'Industrial'),
        ('warehouse', 'Warehouse'),
        ('land', 'Land'),
        ('parking', 'Parking'),
        ('storage', 'Storage'),
    ], required=True, default='residential')
    unit_type_id = fields.Many2one('rem.unit.type')
    bedrooms = fields.Integer(default=1)
    bathrooms = fields.Integer(default=1)
    internal_area = fields.Float(required=True)
    balcony_area = fields.Float(default=0.0)
    total_area = fields.Float(compute='_compute_total_area')
    list_sale_price = fields.Float()
    list_rent_annual = fields.Float(string='Annual List Rent')

    @api.depends('internal_area', 'balcony_area')
    def _compute_total_area(self):
        for rec in self:
            rec.total_area = (rec.internal_area or 0.0) + (rec.balcony_area or 0.0)
