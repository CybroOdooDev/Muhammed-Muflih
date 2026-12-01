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


class RemFloor(models.Model):
    _name = 'rem.floor'
    _description = 'Building Floor'
    _order = 'sequence, level_number desc, name asc'

    name = fields.Char(string='Floor Name', required=True)
    sequence = fields.Integer(default=10)
    building_id = fields.Many2one(
        'rem.building',
        required=True,
        ondelete='cascade',
        index=True,
    )
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        related='building_id.company_id',
        store=True,
        readonly=True,
    )
    level_number = fields.Integer(
        string='Level / Floor Number',
        help='Integer number of the floor; negative values for basement levels (e.g. -1 for B1)',
    )
    floor_plan = fields.Binary(attachment=True, help='SVG or image file of the floor layout')
    floor_plan_filename = fields.Char()
    gross_area = fields.Float()
    unit_ids = fields.One2many('rem.unit', 'floor_id', string='Units')
    unit_count = fields.Integer(compute='_compute_unit_count')

    @api.depends('unit_ids')
    def _compute_unit_count(self):
        for rec in self:
            rec.unit_count = len(rec.unit_ids)

    def action_view_units(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._(
                'Units - %(floor)s (%(building)s)',
                floor=self.name,
                building=self.building_id.name,
            ),
            'res_model': 'rem.unit',
            'view_mode': 'list,kanban,form,pivot,graph',
            'domain': [('floor_id', '=', self.id)],
            'context': {
                'default_floor_id': self.id,
                'default_building_id': self.building_id.id,
                'default_community_id': self.building_id.community_id.id,
            },
        }
