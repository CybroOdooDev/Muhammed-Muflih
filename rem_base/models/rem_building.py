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


class RemBuilding(models.Model):
    _name = 'rem.building'
    _description = 'Real Estate Building'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'image.mixin']
    _order = 'name asc'

    name = fields.Char(string='Building Name', required=True, tracking=True)
    code = fields.Char(required=True, tracking=True)
    community_id = fields.Many2one(
        'rem.community',
        required=True,
        ondelete='restrict',
        tracking=True,
    )
    property_id = fields.Many2one(
        'rem.community',
        string='Property / Community',
        related='community_id',
        store=True,
        readonly=False,
    )
    company_id = fields.Many2one(
        'res.company',
        related='community_id.company_id',
        store=True,
        readonly=True,
    )
    country_id = fields.Many2one(
        'res.country',
        related='community_id.country_id',
        store=True,
        readonly=True,
    )
    state_id = fields.Many2one(
        'res.country.state',
        string='Emirate / State',
        related='community_id.state_id',
        store=True,
        readonly=True,
    )
    plot_number = fields.Char()
    property_type_id = fields.Many2one('rem.property.type')
    building_status = fields.Selection([
        ('planned', 'Planned'),
        ('under_construction', 'Under Construction'),
        ('completed', 'Completed'),
    ], default='completed', tracking=True)
    floor_count = fields.Integer()
    basement_count = fields.Integer()
    year_built = fields.Integer()
    completion_date = fields.Date()
    floor_ids = fields.One2many('rem.floor', 'building_id', string='Floors')
    unit_ids = fields.One2many('rem.unit', 'building_id', string='Units')
    parking_ids = fields.One2many('rem.parking.bay', 'building_id', string='Parking Bays')
    amenity_ids = fields.Many2many(
        'rem.amenity',
        'rem_building_amenity_rel',
        'building_id',
        'amenity_id',
        string='Amenities',
        domain="[('scope', 'in', ['building', 'community', 'all'])]",
    )
    facility_manager_id = fields.Many2one('res.users')
    unit_count = fields.Integer(string='Total Units', compute='_compute_counts_and_occupancy', store=True)
    occupied_count = fields.Integer(string='Occupied Units', compute='_compute_counts_and_occupancy', store=True)
    occupancy_rate = fields.Float(string='Occupancy Rate (%)', compute='_compute_counts_and_occupancy', store=True)
    analytic_account_id = fields.Many2one('account.analytic.account', copy=False)
    description = fields.Html(translate=True)
    active = fields.Boolean(default=True)

    _code_community_uniq = models.Constraint(
        'unique (code, community_id)',
        'The building code must be unique per community!',
    )

    @api.depends('unit_ids', 'unit_ids.status')
    def _compute_counts_and_occupancy(self):
        for rec in self:
            rec.unit_count = len(rec.unit_ids)
            rec.occupied_count = len(rec.unit_ids.filtered(lambda u: u.status in ('leased', 'occupied', 'sold')))
            if rec.unit_count > 0:
                rec.occupancy_rate = round((rec.occupied_count / rec.unit_count) * 100.0, 2)
            else:
                rec.occupancy_rate = 0.0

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

    def action_view_units(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Units - %s', self.name),
            'res_model': 'rem.unit',
            'view_mode': 'list,kanban,form,pivot,graph',
            'domain': [('building_id', '=', self.id)],
            'context': {'default_building_id': self.id, 'default_community_id': self.community_id.id},
        }

    def action_view_floors(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Floors - %s', self.name),
            'res_model': 'rem.floor',
            'view_mode': 'list,form',
            'domain': [('building_id', '=', self.id)],
            'context': {'default_building_id': self.id},
        }

    def action_view_parking_bays(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Parking Bays - %s', self.name),
            'res_model': 'rem.parking.bay',
            'view_mode': 'list,form',
            'domain': [('building_id', '=', self.id)],
            'context': {'default_building_id': self.id},
        }
