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

from odoo.tests.common import TransactionCase, tagged
from odoo.exceptions import UserError, ValidationError
from unittest.mock import patch


@tagged('post_install', '-at_install')
class TestSplitMerge(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.country_ae = cls.env.ref('base.ae')
        cls.company = cls.env.company

        cls.community = cls.env['rem.community'].create({
            'name': 'Split Merge Community',
            'code': 'SMC01',
            'country_id': cls.country_ae.id,
            'company_id': cls.company.id,
        })

        cls.building_a = cls.env['rem.building'].create({
            'name': 'Building A',
            'code': 'BA01',
            'community_id': cls.community.id,
        })

        cls.building_b = cls.env['rem.building'].create({
            'name': 'Building B',
            'code': 'BB01',
            'community_id': cls.community.id,
        })

        cls.unit_large = cls.env['rem.unit'].create({
            'name': 'Large-Unit',
            'building_id': cls.building_a.id,
            'internal_area': 160.0,
            'balcony_area': 40.0, # Total 200.0
        })

        cls.unit_m1 = cls.env['rem.unit'].create({
            'name': 'M1',
            'building_id': cls.building_a.id,
            'internal_area': 50.0,
            'balcony_area': 10.0, # Total 60.0
        })

        cls.unit_m2 = cls.env['rem.unit'].create({
            'name': 'M2',
            'building_id': cls.building_a.id,
            'internal_area': 40.0,
            'balcony_area': 10.0, # Total 50.0
        })

        cls.unit_diff_building = cls.env['rem.unit'].create({
            'name': 'Diff-B',
            'building_id': cls.building_b.id,
            'internal_area': 50.0,
            'balcony_area': 0.0,
        })

    def test_split_success(self):
        """Split a 200 sqm unit into two 100 sqm child units successfully."""
        wizard = self.env['rem.unit.split.wizard'].create({
            'unit_id': self.unit_large.id,
            'line_ids': [
                (0, 0, {
                    'name': 'Child-1',
                    'internal_area': 80.0,
                    'balcony_area': 20.0,
                }),
                (0, 0, {
                    'name': 'Child-2',
                    'internal_area': 80.0,
                    'balcony_area': 20.0,
                }),
            ]
        })
        wizard.action_split()

        self.assertFalse(self.unit_large.active, "Parent unit should be archived after split")
        children = self.env['rem.unit'].search([('parent_unit_id', '=', self.unit_large.id)])
        self.assertEqual(len(children), 2)
        self.assertEqual(sum(children.mapped('total_area')), 200.0)

    def test_split_area_mismatch(self):
        """Splitting with mismatched area should raise ValidationError."""
        wizard = self.env['rem.unit.split.wizard'].create({
            'unit_id': self.unit_large.id,
            'line_ids': [
                (0, 0, {
                    'name': 'Child-1',
                    'internal_area': 50.0,
                    'balcony_area': 10.0,
                }),
                (0, 0, {
                    'name': 'Child-2',
                    'internal_area': 50.0,
                    'balcony_area': 10.0,
                }),
            ]
        })
        with self.assertRaises(ValidationError):
            wizard.action_split()

    def test_split_active_contract_blocked(self):
        """Cannot split unit if _rem_has_active_contract returns True."""
        with patch.object(type(self.unit_large), '_rem_has_active_contract', return_value=True):
            wizard = self.env['rem.unit.split.wizard'].create({
                'unit_id': self.unit_large.id,
                'line_ids': [
                    (0, 0, {'name': 'C1', 'internal_area': 100.0}),
                    (0, 0, {'name': 'C2', 'internal_area': 100.0}),
                ]
            })
            with self.assertRaises(UserError):
                wizard.action_split()

    def test_merge_success(self):
        """Merge M1 (60) and M2 (50) into one 110 sqm unit."""
        wizard = self.env['rem.unit.merge.wizard'].create({
            'unit_ids': [(6, 0, [self.unit_m1.id, self.unit_m2.id])],
            'new_unit_name': 'M-Combined',
        })
        res = wizard.action_merge()
        merged_unit = self.env['rem.unit'].browse(res['res_id'])

        self.assertEqual(merged_unit.name, 'M-Combined')
        self.assertEqual(merged_unit.total_area, 110.0)
        self.assertFalse(self.unit_m1.active)
        self.assertFalse(self.unit_m2.active)
        self.assertIn(self.unit_m1, merged_unit.merged_from_ids)
        self.assertIn(self.unit_m2, merged_unit.merged_from_ids)

    def test_merge_different_buildings(self):
        """Cannot merge units from different buildings."""
        wizard = self.env['rem.unit.merge.wizard'].create({
            'unit_ids': [(6, 0, [self.unit_m1.id, self.unit_diff_building.id])],
            'new_unit_name': 'Invalid-Merge',
        })
        with self.assertRaises(UserError):
            wizard.action_merge()

    def test_merge_list_binding_and_edge_cases(self):
        """Merge action binds to rem.unit list, pre-fills active_ids, and enforces guards."""
        action = self.env.ref('rem_base.action_rem_unit_merge_wizard')
        self.assertEqual(action.binding_model_id.model, 'rem.unit')
        self.assertEqual(action.binding_view_types, 'list')

        wizard = self.env['rem.unit.merge.wizard'].with_context(
            active_model='rem.unit',
            active_ids=[self.unit_m1.id, self.unit_m2.id],
        ).create({'new_unit_name': 'Pre-Filled-Merge'})
        self.assertEqual(wizard.unit_ids, self.unit_m1 | self.unit_m2)
        self.assertEqual(wizard.building_id, self.building_a)
        self.assertEqual(wizard.total_merged_area, 110.0)

        single_wizard = self.env['rem.unit.merge.wizard'].create({
            'unit_ids': [(6, 0, [self.unit_m1.id])],
            'new_unit_name': 'Too-Few',
        })
        with self.assertRaises(UserError):
            single_wizard.action_merge()

        with patch.object(type(self.unit_m1), '_rem_has_active_contract', return_value=True):
            with self.assertRaises(UserError):
                wizard.action_merge()

        split_one = self.env['rem.unit.split.wizard'].create({
            'unit_id': self.unit_large.id,
            'line_ids': [(0, 0, {'name': 'Only-One', 'internal_area': 200.0})],
        })
        with self.assertRaises(UserError):
            split_one.action_split()
