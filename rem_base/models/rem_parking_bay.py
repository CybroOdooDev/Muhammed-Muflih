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


class RemParkingBay(models.Model):
    _name = 'rem.parking.bay'
    _description = 'Parking Bay'
    _order = 'building_id, level, name asc'

    name = fields.Char(string='Bay Number', required=True)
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
    level = fields.Char(string='Level / Floor', help='e.g. Basement 1, Ground, Podium')
    bay_type = fields.Selection([
        ('covered', 'Covered'),
        ('open', 'Open'),
        ('ev', 'EV Charging'),
    ], default='covered', required=True)
    unit_id = fields.Many2one('rem.unit', string='Allocated Unit', ondelete='set null')
    is_rentable = fields.Boolean(string='Rentable Separately', default=False)
    status = fields.Selection([
        ('available', 'Available'),
        ('allocated', 'Allocated'),
        ('leased', 'Leased'),
    ], compute='_compute_status', store=True)
    active = fields.Boolean(default=True)

    @api.depends('unit_id')
    def _compute_status(self):
        for rec in self:
            if rec.unit_id:
                rec.status = 'allocated'
            else:
                rec.status = 'available'
