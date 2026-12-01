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

from odoo import Command, api, fields, models
from odoo.exceptions import UserError


class RemUnitMergeWizard(models.TransientModel):
    _name = 'rem.unit.merge.wizard'
    _description = 'Merge Units Wizard'

    unit_ids = fields.Many2many('rem.unit', string='Units to Merge', required=True)
    new_unit_name = fields.Char(string='New Merged Unit Number', required=True)
    building_id = fields.Many2one('rem.building', compute='_compute_building', store=True)
    floor_id = fields.Many2one('rem.floor')
    unit_type_id = fields.Many2one('rem.unit.type')
    usage = fields.Selection([
        ('residential', 'Residential'),
        ('office', 'Office'),
        ('retail', 'Retail'),
        ('industrial', 'Industrial'),
        ('warehouse', 'Warehouse'),
        ('land', 'Land'),
        ('parking', 'Parking'),
        ('storage', 'Storage'),
    ], default='residential', required=True)
    bedrooms = fields.Integer()
    bathrooms = fields.Integer()
    total_internal_area = fields.Float(compute='_compute_merged_areas')
    total_balcony_area = fields.Float(compute='_compute_merged_areas')
    total_merged_area = fields.Float(compute='_compute_merged_areas')
    list_sale_price = fields.Float()
    list_rent_annual = fields.Float(string='Annual List Rent')

    @api.model
    def default_get(self, fields_list):
        """Pre-populate unit_ids from selected rows in the Units list view."""
        res = super().default_get(fields_list)
        if (
            'unit_ids' in fields_list
            and not res.get('unit_ids')
            and self.env.context.get('active_model') == 'rem.unit'
            and self.env.context.get('active_ids')
        ):
            res['unit_ids'] = [Command.set(self.env.context['active_ids'])]
        return res

    @api.depends('unit_ids')
    def _compute_building(self):
        for rec in self:
            buildings = rec.unit_ids.mapped('building_id')
            rec.building_id = buildings[0] if buildings else False

    @api.depends('unit_ids', 'unit_ids.internal_area', 'unit_ids.balcony_area', 'unit_ids.total_area')
    def _compute_merged_areas(self):
        for rec in self:
            rec.total_internal_area = sum(rec.unit_ids.mapped('internal_area'))
            rec.total_balcony_area = sum(rec.unit_ids.mapped('balcony_area'))
            rec.total_merged_area = sum(rec.unit_ids.mapped('total_area'))

    def action_merge(self):
        self.ensure_one()
        if len(self.unit_ids) < 2:
            raise UserError(self.env._("You must select at least 2 units to merge."))

        buildings = self.unit_ids.mapped('building_id')
        if len(buildings) > 1:
            raise UserError(self.env._("All units to merge must belong to the same building."))

        for u in self.unit_ids:
            if u._rem_has_active_contract():
                raise UserError(self.env._("Unit '%s' cannot be merged because it is associated with an active contract.", u.display_name))

        primary_unit = self.unit_ids[0]
        building = primary_unit.building_id
        floor = self.floor_id or primary_unit.floor_id

        merged_unit = self.env['rem.unit'].create({
            'name': self.new_unit_name,
            'building_id': building.id,
            'floor_id': floor.id if floor else False,
            'unit_type_id': self.unit_type_id.id if self.unit_type_id else primary_unit.unit_type_id.id,
            'usage': self.usage or primary_unit.usage,
            'bedrooms': self.bedrooms or sum(self.unit_ids.mapped('bedrooms')),
            'bathrooms': self.bathrooms or sum(self.unit_ids.mapped('bathrooms')),
            'internal_area': self.total_internal_area,
            'balcony_area': self.total_balcony_area,
            'area_uom_id': primary_unit.area_uom_id.id if primary_unit.area_uom_id else False,
            'merged_from_ids': [(6, 0, self.unit_ids.ids)],
            'list_sale_price': self.list_sale_price or sum(self.unit_ids.mapped('list_sale_price')),
            'list_rent_annual': self.list_rent_annual or sum(self.unit_ids.mapped('list_rent_annual')),
        })

        # Archive source units
        for u in self.unit_ids:
            u.write({'active': False})
            u.message_post(
                body=self.env._("Unit merged into '%s' and archived.", merged_unit.display_name)
            )

        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Merged Unit'),
            'res_model': 'rem.unit',
            'view_mode': 'form',
            'res_id': merged_unit.id,
        }
