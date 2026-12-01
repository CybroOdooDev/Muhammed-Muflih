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

from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests.common import TransactionCase, tagged
from odoo.tools import mute_logger
from psycopg2 import IntegrityError
from unittest.mock import patch


@tagged('post_install', '-at_install')
class TestUnitStatus(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.country_ae = cls.env.ref('base.ae')
        cls.company = cls.env.company

        cls.community = cls.env['rem.community'].create({
            'name': 'Test Community',
            'code': 'TC01',
            'country_id': cls.country_ae.id,
            'company_id': cls.company.id,
        })

        cls.building = cls.env['rem.building'].create({
            'name': 'Test Building',
            'code': 'TB01',
            'community_id': cls.community.id,
        })

        cls.unit = cls.env['rem.unit'].create({
            'name': 'U-101',
            'building_id': cls.building.id,
            'internal_area': 100.0,
            'balcony_area': 20.0,
        })

    def test_default_status(self):
        """Newly created unit should default to 'available'."""
        self.assertEqual(self.unit.status, 'available')
        self.assertEqual(self.unit.total_area, 120.0)

    def test_block_unblock(self):
        """Blocking a unit sets status to 'blocked' and unblocking returns it to available."""
        self.unit.action_block()
        # Using the wizard
        wizard = self.env['rem.unit.block.wizard'].create({
            'unit_id': self.unit.id,
            'reason': 'Water leakage maintenance',
        })
        wizard.action_apply_block()
        self.assertTrue(self.unit.is_blocked)
        self.assertEqual(self.unit.status, 'blocked')
        self.assertEqual(self.unit.block_reason, 'Water leakage maintenance')

        # Unblock
        self.unit.action_unblock()
        self.assertFalse(self.unit.is_blocked)
        self.assertEqual(self.unit.status, 'available')

    def test_status_candidate_priority(self):
        """Test status candidate selection hierarchy (e.g. sold > leased > available)."""
        # Patch _rem_get_status_candidates to simulate downstream modules
        with patch.object(type(self.unit), '_rem_get_status_candidates', return_value=['reserved', 'leased']):
            self.unit._compute_status()
            self.assertEqual(self.unit.status, 'leased')

        with patch.object(type(self.unit), '_rem_get_status_candidates', return_value=['sold', 'occupied']):
            self.unit._compute_status()
            self.assertEqual(self.unit.status, 'sold')

        with patch.object(type(self.unit), '_rem_get_status_candidates', return_value=['booked', 'reserved']):
            self.unit._compute_status()
            self.assertEqual(self.unit.status, 'booked')

    def test_photo_gallery_image_ids_create_and_write(self):
        """Creating or updating Photo Gallery images on a unit stores image_1920 and image_256."""
        png_b64 = (
            'iVBORw0KGgoAAAANSUhEUgAAAAIAAAACCAIAAAD91JpzAAAAFklEQVR4nGP8z8DAwMDAxMDAwMDAAAANHQEDasKb6QAAAABJRU5ErkJggg=='
        )
        created_unit = self.env['rem.unit'].create({
            'name': 'U-Gallery-Create',
            'building_id': self.building.id,
            'image_ids': [
                Command.create({
                    'name': 'front.png',
                    'image_1920': png_b64,
                }),
            ],
        })
        self.assertEqual(len(created_unit.image_ids), 1)
        self.assertTrue(created_unit.image_ids.image_1920)
        self.assertTrue(created_unit.image_ids.image_256)

        res = self.unit.web_save(
            {
                'image_ids': [
                    [0, 'v1', {
                        'name': 'wifi.png',
                        'image_1920': {'filename': 'wifi.png', 'content': png_b64},
                    }],
                ],
            },
            {
                'image_ids': {
                    'fields': {'id': {}, 'name': {}, 'image_1920': {}},
                },
            },
        )
        self.assertEqual(len(self.unit.image_ids), 1)
        self.assertEqual(self.unit.image_ids.name, 'wifi.png')
        self.assertTrue(self.unit.image_ids.image_1920)
        self.assertTrue(self.unit.image_ids.image_256)
        self.assertTrue(res[0]['image_ids'][0]['image_1920'])

        views_info = self.env['rem.unit'].get_views([(False, 'form')])
        unit_form_arch = views_info['views']['form']['arch']
        self.assertIn('image_256', unit_form_arch)
        self.assertIn('image_1920', unit_form_arch)

    def test_unit_sequence_prefix_setting(self):
        """Updating rem_unit_code_prefix in Settings updates newly created unit codes."""
        settings = self.env['res.config.settings'].create({
            'rem_unit_code_prefix': 'TEST',
        })
        settings.set_values()

        new_unit = self.env['rem.unit'].create({
            'name': 'U-Prefixed',
            'building_id': self.building.id,
        })
        self.assertTrue(new_unit.code.startswith('TEST/'), f"Unexpected unit code: {new_unit.code}")

    def test_hierarchy_actions_analytic_parking_and_constraints(self):
        """Verify smart-button actions, auto-analytic creation, parking status, areas, and constraints."""
        sqft_uom = self.env['uom.uom'].search([('name', 'ilike', 'sq ft')], limit=1) or self.env['uom.uom'].search([], limit=1)
        settings = self.env['res.config.settings'].create({
            'rem_area_uom_id': sqft_uom.id,
            'rem_auto_analytic': True,
        })
        settings.set_values()

        comm = self.env['rem.community'].create({
            'name': 'Auto Analytic Community',
            'code': 'AAC01',
            'country_id': self.country_ae.id,
            'company_id': self.company.id,
        })
        self.assertTrue(comm.analytic_account_id)
        self.assertEqual(comm.area_uom_id, sqft_uom)
        self.assertEqual(comm.action_view_buildings()['res_model'], 'rem.building')
        self.assertEqual(comm.action_view_units()['res_model'], 'rem.unit')

        bld = self.env['rem.building'].create({
            'name': 'Auto Analytic Building',
            'code': 'AAB01',
            'community_id': comm.id,
        })
        self.assertTrue(bld.analytic_account_id)
        self.assertEqual(bld.occupancy_rate, 0.0)
        self.assertEqual(bld.action_view_units()['res_model'], 'rem.unit')
        self.assertEqual(bld.action_view_floors()['res_model'], 'rem.floor')
        self.assertEqual(bld.action_view_parking_bays()['res_model'], 'rem.parking.bay')

        floor = self.env['rem.floor'].create({
            'name': 'Floor 1',
            'building_id': bld.id,
        })
        self.assertEqual(floor.action_view_units()['domain'], [('floor_id', '=', floor.id)])

        unit = self.env['rem.unit'].create({
            'name': 'A-101',
            'building_id': bld.id,
            'floor_id': floor.id,
            'usable_area': 90.0,
            'balcony_area': 10.0,
            'listing_price': 500000.0,
        })
        self.assertTrue(unit.analytic_account_id)
        self.assertEqual(unit.display_name, 'AAB01 / A-101')
        self.assertEqual(unit.internal_area, 90.0)
        self.assertEqual(unit.list_sale_price, 500000.0)
        self.assertEqual(unit.price_per_area, 5000.0)
        self.assertEqual(comm.building_count, 1)
        self.assertEqual(floor.unit_count, 1)

        with patch.object(type(unit), '_rem_get_status_candidates', return_value=['sold']):
            unit._compute_status()
            self.assertEqual(bld.occupied_count, 1)
            self.assertEqual(bld.occupancy_rate, 100.0)

        bay = self.env['rem.parking.bay'].create({
            'name': 'P-01',
            'building_id': bld.id,
        })
        self.assertEqual(bay.status, 'available')
        bay.unit_id = unit
        self.assertEqual(bay.status, 'allocated')
        self.assertEqual(unit.parking_bay_count, 1)

        split_action = unit.action_open_split_wizard()
        self.assertEqual(split_action['res_model'], 'rem.unit.split.wizard')
        with patch.object(type(unit), '_rem_has_active_contract', return_value=True):
            with self.assertRaises(UserError):
                unit.action_open_split_wizard()

        with self.assertRaises(ValidationError):
            self.env['rem.unit'].create({'name': 'Neg-Int', 'building_id': bld.id, 'internal_area': -5.0})
        with self.assertRaises(ValidationError):
            self.env['rem.unit'].create({'name': 'Neg-Bal', 'building_id': bld.id, 'balcony_area': -5.0})

        with mute_logger('odoo.sql_db'):
            with self.assertRaises(IntegrityError), self.env.cr.savepoint():
                self.env['rem.community'].create({
                    'name': 'Dup Community',
                    'code': 'AAC01',
                    'country_id': self.country_ae.id,
                    'company_id': self.company.id,
                })
            with self.assertRaises(IntegrityError), self.env.cr.savepoint():
                self.env['rem.building'].create({
                    'name': 'Dup Building',
                    'code': 'AAB01',
                    'community_id': comm.id,
                })
