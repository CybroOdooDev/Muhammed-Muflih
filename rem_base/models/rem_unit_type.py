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


class RemUnitType(models.Model):
    _name = 'rem.unit.type'
    _description = 'Real Estate Unit Type'
    _order = 'sequence, name asc'

    name = fields.Char(string='Type Name', required=True, translate=True)
    code = fields.Char()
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
    default_bedrooms = fields.Integer(default=1)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)


class RemPropertyType(models.Model):
    _name = 'rem.property.type'
    _description = 'Property Category / Type'
    _order = 'name asc'

    name = fields.Char(string='Property Type', required=True, translate=True)
    code = fields.Char()
    category = fields.Selection([
        ('residential', 'Residential'),
        ('commercial', 'Commercial'),
        ('mixed_use', 'Mixed Use'),
        ('industrial', 'Industrial'),
    ], default='residential')
    active = fields.Boolean(default=True)


class RemViewType(models.Model):
    _name = 'rem.view.type'
    _description = 'Property View Type'
    _order = 'name asc'

    name = fields.Char(string='View Name', required=True, translate=True)
    code = fields.Char()
    active = fields.Boolean(default=True)
