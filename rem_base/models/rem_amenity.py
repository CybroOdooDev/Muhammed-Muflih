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

from odoo import fields, models


class RemAmenity(models.Model):
    _name = 'rem.amenity'
    _description = 'Property Amenity'
    _order = 'name asc'

    name = fields.Char(string='Amenity Name', required=True, translate=True)
    scope = fields.Selection([
        ('community', 'Community'),
        ('building', 'Building'),
        ('unit', 'Unit'),
        ('all', 'All Levels'),
    ], default='all', required=True)
    icon = fields.Char(help='FontAwesome or icon identifier, e.g. fa-swimming-pool')
    active = fields.Boolean(default=True)
