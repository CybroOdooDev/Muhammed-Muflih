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
from odoo.exceptions import ValidationError


class RemUnitOwnership(models.Model):
    _name = 'rem.unit.ownership'
    _description = 'Unit Ownership Register'
    _order = 'date_from desc, id desc'

    unit_id = fields.Many2one(
        'rem.unit',
        required=True,
        ondelete='cascade',
        index=True,
    )
    partner_id = fields.Many2one(
        'res.partner',
        string='Owner',
        required=True,
        index=True,
    )
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        related='unit_id.company_id',
        store=True,
        readonly=True,
    )
    share_percent = fields.Float(
        string='Share Percentage (%)',
        required=True,
        default=100.0,
        digits=(5, 2),
    )
    date_from = fields.Date(
        string='Ownership From',
        required=True,
        default=fields.Date.context_today,
    )
    date_to = fields.Date(string='Ownership To')
    title_ref = fields.Char(string='Title Deed / Registration Ref')
    source = fields.Selection([
        ('initial', 'Initial Registration'),
        ('sale', 'Sale Contract'),
        ('transfer', 'Title Transfer'),
        ('inheritance', 'Inheritance'),
    ], default='initial', required=True)
    is_active = fields.Boolean(
        compute='_compute_is_active',
        store=True,
        index=True,
    )

    @api.depends('date_from', 'date_to')
    def _compute_is_active(self):
        today = fields.Date.context_today(self)
        for rec in self:
            if rec.date_from and rec.date_from > today:
                rec.is_active = False
            elif rec.date_to and rec.date_to < today:
                rec.is_active = False
            else:
                rec.is_active = True

    @api.constrains('share_percent')
    def _check_share_positive(self):
        for rec in self:
            if rec.share_percent <= 0:
                raise ValidationError(self.env._("Ownership share percentage must be strictly greater than 0%."))

    @api.constrains('share_percent', 'is_active', 'unit_id', 'date_to')
    def _check_ownership_share(self):
        for unit in self.mapped('unit_id'):
            active_ownerships = self.search([
                ('unit_id', '=', unit.id),
                ('is_active', '=', True),
            ])
            total_active_share = sum(active_ownerships.mapped('share_percent'))
            if total_active_share > 100.0001:
                raise ValidationError(
                    self.env._(
                        "Total active ownership shares for unit '%(unit)s' cannot exceed 100%% (current total: %(total).2f%%).",
                        unit=unit.display_name,
                        total=total_active_share,
                    )
                )
            if unit.ownership_type == 'sold' and abs(total_active_share - 100.0) > 0.01:
                raise ValidationError(
                    self.env._(
                        "A sold unit ('%(unit)s') must have active ownership shares totaling exactly 100%% (current total: %(total).2f%%).",
                        unit=unit.display_name,
                        total=total_active_share,
                    )
                )
