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
from odoo.exceptions import ValidationError, UserError


class RemUnit(models.Model):
    _name = 'rem.unit'
    _description = 'Real Estate Unit'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'image.mixin']
    _order = 'building_id, name asc'

    name = fields.Char(string='Unit Number', required=True, tracking=True)
    code = fields.Char(string='Unit Reference', readonly=True, copy=False, default=lambda self: self.env._('New'))
    building_id = fields.Many2one(
        'rem.building',
        required=True,
        index=True,
        tracking=True,
    )
    floor_id = fields.Many2one(
        'rem.floor',
        domain="[('building_id', '=', building_id)]",
    )
    community_id = fields.Many2one(
        'rem.community',
        string='Community',
        related='building_id.community_id',
        store=True,
        index=True,
        readonly=True,
    )
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        related='building_id.company_id',
        store=True,
        index=True,
        readonly=True,
    )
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
    ], required=True, default='residential', tracking=True)
    bedrooms = fields.Integer()
    bedroom_count = fields.Integer(string='Bedrooms Count', related='bedrooms', store=True, readonly=False)
    bathrooms = fields.Integer()
    bathroom_count = fields.Integer(string='Bathrooms Count', related='bathrooms', store=True, readonly=False)
    maid_room = fields.Boolean()
    furnishing = fields.Selection([
        ('unfurnished', 'Unfurnished'),
        ('semi', 'Semi Furnished'),
        ('furnished', 'Furnished'),
    ], default='unfurnished')
    view_type_id = fields.Many2one('rem.view.type')
    internal_area = fields.Float()
    balcony_area = fields.Float()
    total_area = fields.Float(compute='_compute_total_area', store=True)
    usable_area = fields.Float(
        compute='_compute_usable_area',
        inverse='_inverse_usable_area',
        store=True,
        help="Net usable area (defaults to total_area or internal_area)",
    )
    gross_area = fields.Float(
        compute='_compute_gross_area',
        inverse='_inverse_gross_area',
        store=True,
        help="Gross floor area (defaults to total_area)",
    )
    area_uom_id = fields.Many2one(
        'uom.uom',
        string='Area UoM',
        default=lambda self: self._default_area_uom(),
    )
    amenity_ids = fields.Many2many(
        'rem.amenity',
        'rem_unit_amenity_rel',
        'unit_id',
        'amenity_id',
        string='Amenities',
    )
    parking_ids = fields.One2many('rem.parking.bay', 'unit_id', string='Parking Bays')
    parking_bay_count = fields.Integer(
        compute='_compute_parking_bay_count',
    )

    @api.depends('parking_ids')
    def _compute_parking_bay_count(self):
        for rec in self:
            rec.parking_bay_count = len(rec.parking_ids)

    ownership_type = fields.Selection([
        ('company_owned', 'Company Owned'),
        ('managed', 'Managed'),
        ('sold', 'Sold'),
        ('leased_in', 'Leased In'),
    ], default='company_owned', tracking=True)
    ownership_ids = fields.One2many('rem.unit.ownership', 'unit_id', string='Ownership History')
    current_owner_ids = fields.Many2many(
        'res.partner',
        string='Current Owners',
        compute='_compute_current_owners',
        store=True,
    )
    owner_id = fields.Many2one(
        'res.partner',
        string='Primary Owner',
        compute='_compute_primary_owner',
        inverse='_inverse_primary_owner',
        store=True,
        index=True,
        help="Primary unit owner (first active owner)",
    )
    status = fields.Selection([
        ('available', 'Available'),
        ('reserved', 'Reserved'),
        ('booked', 'Booked'),
        ('sold', 'Sold'),
        ('leased', 'Leased'),
        ('occupied', 'Occupied'),
        ('blocked', 'Blocked'),
        ('maintenance', 'Maintenance'),
    ], compute='_compute_status', store=True, tracking=True, default='available')
    is_blocked = fields.Boolean(default=False, tracking=True)
    block_reason = fields.Char(tracking=True)

    list_sale_price = fields.Monetary(currency_field='currency_id')
    list_rent_annual = fields.Monetary(string='Annual List Rent', currency_field='currency_id')
    listing_price = fields.Monetary(
        compute='_compute_listing_price',
        inverse='_inverse_listing_price',
        store=True,
        currency_field='currency_id',
        help="Display listing price (defaults to list_sale_price or list_rent_annual)",
    )
    price_per_area = fields.Monetary(string='Price / Area', compute='_compute_price_per_area', currency_field='currency_id')
    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        related='company_id.currency_id',
        readonly=True,
    )

    parent_unit_id = fields.Many2one('rem.unit', string='Parent Unit (Split Source)', readonly=True, copy=False)
    child_unit_ids = fields.One2many('rem.unit', 'parent_unit_id', string='Child Units (from Split)')
    merged_from_ids = fields.Many2many(
        'rem.unit',
        'rem_unit_merged_rel',
        'unit_id',
        'merged_source_id',
        string='Merged From Units',
        readonly=True,
        copy=False,
        context={'active_test': False},
    )
    analytic_account_id = fields.Many2one('account.analytic.account', copy=False)
    image_ids = fields.One2many('rem.unit.image', 'unit_id', string='Photo Gallery')
    active = fields.Boolean(default=True)

    def _default_area_uom(self):
        uom_id = self.env['ir.config_parameter'].sudo().get_int('rem_base.area_uom_id')
        if uom_id:
            uom = self.env['uom.uom'].browse(uom_id)
            if uom.exists():
                return uom.id
        sqft = self.env['uom.uom'].search([('name', 'ilike', 'sq ft')], limit=1)
        if sqft:
            return sqft.id
        m2 = self.env['uom.uom'].search([('name', 'ilike', 'm²')], limit=1)
        if m2:
            return m2.id
        return self.env['uom.uom'].search([], limit=1).id

    @api.depends('building_id.code', 'name')
    def _compute_display_name(self):
        for unit in self:
            b_code = unit.building_id.code or unit.building_id.name or ""
            u_name = unit.name or ""
            unit.display_name = f"{b_code} / {u_name}" if b_code else u_name

    @api.depends('internal_area', 'balcony_area')
    def _compute_total_area(self):
        for unit in self:
            unit.total_area = (unit.internal_area or 0.0) + (unit.balcony_area or 0.0)

    @api.depends('total_area', 'internal_area')
    def _compute_usable_area(self):
        for unit in self:
            if not unit.usable_area:
                unit.usable_area = unit.internal_area or unit.total_area or 0.0

    def _inverse_usable_area(self):
        for unit in self:
            if not unit.internal_area and unit.usable_area:
                unit.internal_area = unit.usable_area

    @api.depends('total_area', 'internal_area', 'balcony_area')
    def _compute_gross_area(self):
        for unit in self:
            if not unit.gross_area:
                unit.gross_area = unit.total_area or ((unit.internal_area or 0.0) + (unit.balcony_area or 0.0))

    def _inverse_gross_area(self):
        pass

    @api.constrains('internal_area', 'balcony_area')
    def _check_area(self):
        for unit in self:
            if (unit.internal_area or 0.0) < 0:
                raise ValidationError(self.env._("Internal area cannot be negative for unit '%s'.", unit.display_name))
            if (unit.balcony_area or 0.0) < 0:
                raise ValidationError(self.env._("Balcony area cannot be negative for unit '%s'.", unit.display_name))

    @api.depends('list_sale_price', 'list_rent_annual')
    def _compute_listing_price(self):
        for unit in self:
            if not unit.listing_price:
                unit.listing_price = unit.list_sale_price or unit.list_rent_annual or 0.0

    def _inverse_listing_price(self):
        for unit in self:
            if not unit.list_sale_price and not unit.list_rent_annual and unit.listing_price:
                unit.list_sale_price = unit.listing_price

    @api.depends('list_sale_price', 'total_area')
    def _compute_price_per_area(self):
        for unit in self:
            if unit.total_area > 0 and unit.list_sale_price:
                unit.price_per_area = unit.list_sale_price / unit.total_area
            else:
                unit.price_per_area = 0.0

    @api.depends('ownership_ids.is_active', 'ownership_ids.partner_id')
    def _compute_current_owners(self):
        for unit in self:
            active_ownerships = unit.ownership_ids.filtered(lambda o: o.is_active)
            unit.current_owner_ids = active_ownerships.mapped('partner_id')

    @api.depends('ownership_ids.is_active', 'ownership_ids.partner_id', 'current_owner_ids')
    def _compute_primary_owner(self):
        for unit in self:
            if not unit.owner_id:
                unit.owner_id = unit.current_owner_ids[:1] or False

    def _inverse_primary_owner(self):
        for unit in self:
            if unit.owner_id and unit.owner_id not in unit.current_owner_ids:
                unit.current_owner_ids = [(4, unit.owner_id.id)]

    @api.depends('is_blocked')
    def _compute_status(self):
        priority_map = {
            'sold': 10,
            'occupied': 9,
            'leased': 8,
            'booked': 7,
            'reserved': 6,
            'maintenance': 5,
            'available': 1,
        }
        for unit in self:
            if unit.is_blocked:
                unit.status = 'blocked'
                continue
            candidates = unit._rem_get_status_candidates()
            if candidates:
                best_status = max(candidates, key=lambda s: priority_map.get(s, 0))
                unit.status = best_status
            else:
                unit.status = 'available'

    def _rem_get_status_candidates(self):
        """Hook method extended by other modules (rem_lease, rem_sales, etc.)
        Returns a list of status candidate strings."""
        return []

    def _rem_has_active_contract(self):
        """Hook method extended by lease and sales modules.
        Returns True if the unit has an active contract."""
        return False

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
                    'name': f"{rec.building_id.code}/{rec.name}",
                    'plan_id': plan.id,
                    'company_id': rec.company_id.id if rec.company_id else self.env.company.id,
                })
                rec.analytic_account_id = account.id

    @api.model
    def _sync_unit_sequence_prefix(self):
        """Keep the rem.unit ir.sequence prefix aligned with rem_base.unit_code_prefix."""
        raw_prefix = self.env['ir.config_parameter'].sudo().get_str('rem_base.unit_code_prefix', 'UNIT')
        prefix = (raw_prefix or 'UNIT').strip().rstrip('/') or 'UNIT'
        seq = self.env['ir.sequence'].sudo().search([
            ('code', '=', 'rem.unit'),
            ('company_id', 'in', [self.env.company.id, False]),
        ], order='company_id desc', limit=1)
        if seq:
            expected_prefix = f"{prefix}/%(range_year)s/"
            if seq.prefix != expected_prefix:
                seq.prefix = expected_prefix

    @api.model_create_multi
    def create(self, vals_list):
        new_label = self.env._('New')
        if any(vals.get('code', new_label) == new_label for vals in vals_list):
            self._sync_unit_sequence_prefix()
        normalized_vals_list = []
        for vals in vals_list:
            if vals.get('code', new_label) == new_label:
                seq_code = self.env['ir.sequence'].next_by_code('rem.unit') or new_label
                vals = {**vals, 'code': seq_code}
            normalized_vals_list.append(vals)
        records = super().create(normalized_vals_list)
        records._create_analytic_account()
        return records

    def action_block(self):
        self.ensure_one()
        return {
            'name': self.env._('Block Unit'),
            'type': 'ir.actions.act_window',
            'res_model': 'rem.unit.block.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_unit_id': self.id},
        }

    def action_unblock(self):
        for unit in self:
            if unit.is_blocked:
                unit.write({
                    'is_blocked': False,
                    'block_reason': False,
                })
                unit.message_post(body=self.env._("Unit has been unblocked."))

    def action_open_split_wizard(self):
        self.ensure_one()
        if self._rem_has_active_contract():
            raise UserError(self.env._("Unit '%s' cannot be split because it is associated with an active contract.", self.display_name))
        return {
            'name': self.env._('Split Unit'),
            'type': 'ir.actions.act_window',
            'res_model': 'rem.unit.split.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_unit_id': self.id,
            },
        }


class RemUnitImage(models.Model):
    _name = 'rem.unit.image'
    _description = 'Unit Photo Gallery Image'
    _inherit = ['image.mixin']
    _order = 'sequence, id'

    unit_id = fields.Many2one(
        'rem.unit',
        required=True,
        ondelete='cascade',
        index=True,
    )
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        related='unit_id.company_id',
        store=True,
        readonly=True,
    )
    name = fields.Char(string='Title', default='Photo')
    sequence = fields.Integer(default=10)
