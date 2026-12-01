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


class ResPartner(models.Model):
    _inherit = 'res.partner'

    name_ar = fields.Char(string='Arabic Name')
    rem_id_type = fields.Selection([
        ('national_id', 'National ID'),
        ('residency_id', 'Residency ID / Iqama'),
        ('passport', 'Passport'),
        ('trade_licence', 'Trade Licence'),
        ('cr', 'Commercial Registration (CR)'),
    ], string='ID Type')
    rem_id_number = fields.Char(string='ID / CR / Licence Number')
    rem_id_expiry = fields.Date(string='ID Expiry Date')
    rem_nationality_id = fields.Many2one('res.country', string='Nationality')
    rem_ownership_ids = fields.One2many(
        'rem.unit.ownership',
        'partner_id',
        string='Property Ownerships',
    )

    rem_is_owner = fields.Boolean(
        string='Is Property Owner',
        compute='_compute_rem_is_owner',
        store=True,
        index=True,
    )
    rem_unit_count = fields.Integer(
        string='Owned Units Count',
        compute='_compute_rem_unit_count',
    )

    def _get_active_ownerships(self):
        """Return active ownership records for the partner."""
        self.ensure_one()
        return self.rem_ownership_ids.filtered('is_active')

    @api.depends('rem_ownership_ids.is_active')
    def _compute_rem_is_owner(self):
        for partner in self:
            partner.rem_is_owner = bool(partner._get_active_ownerships())

    @api.depends('rem_ownership_ids.is_active', 'rem_ownership_ids.unit_id')
    def _compute_rem_unit_count(self):
        for partner in self:
            partner.rem_unit_count = len(partner._get_active_ownerships().mapped('unit_id'))

    def action_view_owned_units(self):
        self.ensure_one()
        unit_ids = self._get_active_ownerships().mapped('unit_id').ids
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Owned Units - %s', self.name),
            'res_model': 'rem.unit',
            'view_mode': 'list,kanban,form',
            'domain': [('id', 'in', unit_ids)],
        }
