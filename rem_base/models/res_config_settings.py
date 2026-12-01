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


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    rem_area_uom_id = fields.Many2one(
        'uom.uom',
        string='Default Area Unit of Measure',
        config_parameter='rem_base.area_uom_id',
        help='Default unit of measure for community, building, and unit area (sq ft or m²).',
    )
    rem_auto_analytic = fields.Boolean(
        string='Automatic Property Analytic Accounts',
        config_parameter='rem_base.auto_analytic',
        help='Automatically create analytic accounts under Property plan for communities, buildings, and units.',
    )
    rem_unit_code_prefix = fields.Char(
        string='Unit Code Sequence Prefix',
        config_parameter='rem_base.unit_code_prefix',
        default='UNIT',
        help='Prefix used when generating unit sequence references.',
    )

    def set_values(self):
        res = super().set_values()
        self.env['rem.unit']._sync_unit_sequence_prefix()
        return res
