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


class RemCommunity(models.Model):
    _name = 'rem.community'
    _description = 'Real Estate Community'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'image.mixin']
    _order = 'name asc'

    name = fields.Char(string='Community Name', required=True, translate=True, tracking=True)
    code = fields.Char(required=True, tracking=True)
    company_id = fields.Many2one(
        'res.company',
        required=True,
        default=lambda self: self.env.company,
        tracking=True,
    )
    country_id = fields.Many2one(
        'res.country',
        required=True,
        default=lambda self: self.env.company.country_id,
        tracking=True,
    )
    state_id = fields.Many2one(
        'res.country.state',
        string='Emirate / Region',
        domain="[('country_id', '=', country_id)]",
        tracking=True,
    )
    city = fields.Char()
    district = fields.Char()
    latitude = fields.Float(digits=(10, 7))
    longitude = fields.Float(digits=(10, 7))
    master_developer_id = fields.Many2one('res.partner')
    land_area = fields.Float(string='Plot / Land Area')
    area_uom_id = fields.Many2one(
        'uom.uom',
        string='Area UoM',
        default=lambda self: self._default_area_uom(),
    )
    building_ids = fields.One2many('rem.building', 'community_id', string='Buildings')
    building_count = fields.Integer(compute='_compute_counts', store=True)
    unit_count = fields.Integer(compute='_compute_counts', store=True)
    analytic_account_id = fields.Many2one('account.analytic.account', copy=False)
    description = fields.Html(translate=True)
    active = fields.Boolean(default=True)

    _code_company_uniq = models.Constraint(
        'unique (code, company_id)',
        'The community code must be unique per company!',
    )

    def _default_area_uom(self):
        uom_id = self.env['ir.config_parameter'].sudo().get_int('rem_base.area_uom_id')
        if uom_id:
            uom = self.env['uom.uom'].browse(uom_id)
            if uom.exists():
                return uom.id
        # Fallback to sq ft or m2 if available
        sqft = self.env['uom.uom'].search([('name', 'ilike', 'sq ft')], limit=1)
        if sqft:
            return sqft.id
        m2 = self.env['uom.uom'].search([('name', 'ilike', 'm²')], limit=1)
        if m2:
            return m2.id
        return self.env['uom.uom'].search([], limit=1).id

    @api.depends('building_ids', 'building_ids.unit_count')
    def _compute_counts(self):
        for rec in self:
            rec.building_count = len(rec.building_ids)
            rec.unit_count = sum(rec.building_ids.mapped('unit_count'))

    def _create_analytic_account(self):
        auto_analytic = self.env['ir.config_parameter'].sudo().get_bool('rem_base.auto_analytic')
        if not auto_analytic:
            return
        plan = self.env['account.analytic.plan'].search([('name', 'in', ['Property', 'Real Estate Properties'])], limit=1)
        if not plan:
            plan = self.env['account.analytic.plan'].create({
                'name': 'Property',
                'description': 'Real Estate Property Plan',
            })
        for rec in self:
            if not rec.analytic_account_id:
                account = self.env['account.analytic.account'].create({
                    'name': f"{rec.code} - {rec.name}",
                    'plan_id': plan.id,
                    'company_id': rec.company_id.id if rec.company_id else self.env.company.id,
                })
                rec.analytic_account_id = account.id

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._create_analytic_account()
        return records

    def action_view_buildings(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Buildings - %s', self.name),
            'res_model': 'rem.building',
            'view_mode': 'list,kanban,form',
            'domain': [('community_id', '=', self.id)],
            'context': {'default_community_id': self.id},
        }

    def action_view_units(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Units - %s', self.name),
            'res_model': 'rem.unit',
            'view_mode': 'list,kanban,form,pivot,graph',
            'domain': [('community_id', '=', self.id)],
            'context': {'default_community_id': self.id},
        }
