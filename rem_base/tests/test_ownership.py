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

from datetime import timedelta
from odoo.tests.common import TransactionCase, tagged
from odoo.exceptions import ValidationError
from odoo import fields


@tagged('post_install', '-at_install')
class TestOwnership(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.country_ae = cls.env.ref('base.ae')
        cls.company = cls.env.company

        cls.partner_a = cls.env['res.partner'].create({
            'name': 'Owner Alpha',
            'rem_id_type': 'national_id',
            'rem_id_number': '784-1111-1111111-1',
        })

        cls.partner_b = cls.env['res.partner'].create({
            'name': 'Owner Beta',
            'rem_id_type': 'national_id',
            'rem_id_number': '784-2222-2222222-2',
        })

        cls.community = cls.env['rem.community'].create({
            'name': 'Ownership Community',
            'code': 'OC01',
            'country_id': cls.country_ae.id,
            'company_id': cls.company.id,
        })

        cls.building = cls.env['rem.building'].create({
            'name': 'Ownership Building',
            'code': 'OB01',
            'community_id': cls.community.id,
        })

        cls.unit = cls.env['rem.unit'].create({
            'name': 'Unit-Own',
            'building_id': cls.building.id,
            'internal_area': 100.0,
        })

    def test_single_owner_success(self):
        """Registering a 100% owner automatically updates partner ownership fields."""
        ownership = self.env['rem.unit.ownership'].create({
            'unit_id': self.unit.id,
            'partner_id': self.partner_a.id,
            'share_percent': 100.0,
            'date_from': fields.Date.today(),
        })
        self.assertTrue(ownership.is_active)
        self.assertTrue(self.partner_a.rem_is_owner)
        self.assertEqual(self.partner_a.rem_unit_count, 1)

        action = self.partner_a.action_view_owned_units()
        self.assertEqual(action['res_model'], 'rem.unit')
        self.assertEqual(action['domain'], [('id', 'in', [self.unit.id])])

        # Expired ownership becomes inactive and updates partner flags
        ownership.write({
            'date_from': fields.Date.today() - timedelta(days=10),
            'date_to': fields.Date.today() - timedelta(days=1),
        })
        self.assertFalse(ownership.is_active)
        self.assertFalse(self.partner_a.rem_is_owner)
        self.assertEqual(self.partner_a.rem_unit_count, 0)

    def test_joint_owners_success(self):
        """Registering two joint owners with 60% and 40% succeeds."""
        self.env['rem.unit.ownership'].create({
            'unit_id': self.unit.id,
            'partner_id': self.partner_a.id,
            'share_percent': 60.0,
            'date_from': fields.Date.today(),
        })
        self.env['rem.unit.ownership'].create({
            'unit_id': self.unit.id,
            'partner_id': self.partner_b.id,
            'share_percent': 40.0,
            'date_from': fields.Date.today(),
        })
        self.unit._compute_current_owners()
        self.assertIn(self.partner_a, self.unit.current_owner_ids)
        self.assertIn(self.partner_b, self.unit.current_owner_ids)

    def test_exceeding_100_percent_fails(self):
        """Active ownership total exceeding 100% raises ValidationError."""
        self.env['rem.unit.ownership'].create({
            'unit_id': self.unit.id,
            'partner_id': self.partner_a.id,
            'share_percent': 70.0,
            'date_from': fields.Date.today(),
        })
        with self.assertRaises(ValidationError):
            self.env['rem.unit.ownership'].create({
                'unit_id': self.unit.id,
                'partner_id': self.partner_b.id,
                'share_percent': 40.0, # 70 + 40 = 110%
                'date_from': fields.Date.today(),
            })

    def test_sold_unit_requires_100_percent(self):
        """When unit ownership_type is 'sold', active share must equal 100%."""
        self.unit.write({'ownership_type': 'sold'})
        with self.assertRaises(ValidationError):
            self.env['rem.unit.ownership'].create({
                'unit_id': self.unit.id,
                'partner_id': self.partner_a.id,
                'share_percent': 80.0, # Not 100%
                'date_from': fields.Date.today(),
            })

    def test_ownership_share_must_be_positive_and_future_inactive(self):
        """Non-positive shares fail validation; future ownerships start inactive."""
        with self.assertRaises(ValidationError):
            self.env['rem.unit.ownership'].create({
                'unit_id': self.unit.id,
                'partner_id': self.partner_a.id,
                'share_percent': 0.0,
                'date_from': fields.Date.today(),
            })

        future_own = self.env['rem.unit.ownership'].create({
            'unit_id': self.unit.id,
            'partner_id': self.partner_a.id,
            'share_percent': 50.0,
            'date_from': fields.Date.today() + timedelta(days=5),
        })
        self.assertFalse(future_own.is_active)
        self.assertFalse(self.partner_a.rem_is_owner)
