# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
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
#############################################################################
from odoo import Command
from odoo.exceptions import UserError
from odoo.tests.common import tagged

from .common import SubscriptionTestCommon


@tagged('post_install', '-at_install')
class TestSubscriptionPlansAndModels(SubscriptionTestCommon):
    """Tests for subscription plans, pricing matrices, ramps, remarks, templates, and auxiliary models."""

    def test_01_plan_billing_periods_all_units(self):
        """Test _compute_billing_period across all units and cycle values, including batch recordsets."""
        Plan = self.env['subscription.plan']
        p_daily = Plan.create({
            'name': 'Daily', 'product_id': self.product.id,
            'billing_period_value': 1, 'billing_period_unit': 'days',
        })
        p_custom_days = Plan.create({
            'name': 'Custom Days', 'product_id': self.product.id,
            'billing_period_value': 10, 'billing_period_unit': 'days',
        })
        p_weekly = Plan.create({
            'name': 'Weekly', 'product_id': self.product.id,
            'billing_period_value': 1, 'billing_period_unit': 'weeks',
        })
        p_custom_weeks = Plan.create({
            'name': 'Bi-Weekly', 'product_id': self.product.id,
            'billing_period_value': 2, 'billing_period_unit': 'weeks',
        })
        p_quarterly = Plan.create({
            'name': 'Quarterly', 'product_id': self.product.id,
            'billing_period_value': 3, 'billing_period_unit': 'months',
        })
        p_semi = Plan.create({
            'name': 'Semi-Annual', 'product_id': self.product.id,
            'billing_period_value': 6, 'billing_period_unit': 'months',
        })
        p_twelve_months = Plan.create({
            'name': 'Annual Months', 'product_id': self.product.id,
            'billing_period_value': 12, 'billing_period_unit': 'months',
        })
        p_custom_months = Plan.create({
            'name': 'Custom Months', 'product_id': self.product.id,
            'billing_period_value': 4, 'billing_period_unit': 'months',
        })
        p_multi_year = Plan.create({
            'name': 'Multi Year', 'product_id': self.product.id,
            'billing_period_value': 2, 'billing_period_unit': 'years',
        })
        p_zero = Plan.create({
            'name': 'Zero Val', 'product_id': self.product.id,
            'billing_period_value': 0, 'billing_period_unit': 'months',
        })

        self.assertEqual(p_daily.billing_period, 'daily')
        self.assertEqual(p_custom_days.billing_period, 'custom')
        self.assertEqual(p_custom_days.custom_days, 10)
        self.assertEqual(p_weekly.billing_period, 'weekly')
        self.assertEqual(p_custom_weeks.billing_period, 'custom')
        self.assertEqual(p_custom_weeks.custom_days, 14)
        self.assertEqual(self.plan_monthly.billing_period, 'monthly')
        self.assertEqual(p_quarterly.billing_period, 'quarterly')
        self.assertEqual(p_semi.billing_period, 'semi_annually')
        self.assertEqual(p_twelve_months.billing_period, 'yearly')
        self.assertEqual(p_custom_months.billing_period, 'custom')
        self.assertEqual(p_custom_months.custom_days, 120)
        self.assertEqual(self.plan_yearly.billing_period, 'yearly')
        self.assertEqual(p_multi_year.billing_period, 'custom')
        self.assertEqual(p_multi_year.custom_days, 730)

        all_plans = (
            p_daily + p_custom_days + p_weekly + p_custom_weeks
            + p_quarterly + p_semi + p_twelve_months + p_custom_months + p_multi_year + p_zero
        )
        all_plans._compute_billing_period()

    def test_02_plan_total_price_and_ramps_and_remarks(self):
        """Test _compute_total_price branches, ramp name computation, and remark creation."""
        plan_product_only = self.env['subscription.plan'].create({
            'name': 'Product Only Plan',
            'product_id': self.product.id,
        })
        self.assertEqual(plan_product_only.total_price, 100.0)

        plan_with_ramps = self.env['subscription.plan'].create({
            'name': 'Ramp Only Plan',
            'product_id': self.product.id,
            'ramp_ids': [
                Command.create({'start_cycle': 3, 'end_cycle': 6, 'price_unit': 80.0}),
                Command.create({'start_cycle': 1, 'end_cycle': 2, 'price_unit': 55.0}),
                Command.create({'start_cycle': 0, 'end_cycle': 0, 'price_unit': 99.0}),
            ],
        })
        self.assertEqual(plan_with_ramps.total_price, 99.0)
        ramps = plan_with_ramps.ramp_ids.sorted('id')
        self.assertEqual(ramps[0].name, 'Cycle 3 to 6')
        self.assertEqual(ramps[2].name, 'New Ramp Rule')

        plan_with_pricing = self.env['subscription.plan'].create({
            'name': 'Matrix Priced Plan',
            'product_id': self.product.id,
            'pricing_ids': [
                Command.create({
                    'product_template_id': self.product_tmpl.id,
                    'pricelist_id': self.pricelist.id,
                    'price': 75.0,
                }),
                Command.create({
                    'product_template_id': self.product_tmpl.id,
                    'price': 25.0,
                }),
            ],
            'remark_ids': [
                Command.create({'name': '24/7 Support', 'sequence': 1}),
            ],
        })
        self.assertEqual(plan_with_pricing.total_price, 100.0)

        plan_empty = self.env['subscription.plan'].new({'name': 'No Product Plan'})
        self.assertEqual(plan_empty.total_price, 0.0)

        # Multi-recordset compute across all three persistent modes
        (plan_product_only + plan_with_ramps + plan_with_pricing)._compute_total_price()

    def test_03_plan_counts_actions_and_unlink_protection(self):
        """Test smart button counts, window actions, and ondelete guard on used vs unused plans."""
        unused_plan = self.env['subscription.plan'].create({
            'name': 'Disposable Plan',
            'product_id': self.product.id,
        })
        unused_plan.unlink()
        self.assertFalse(unused_plan.exists())

        order = self._create_subscription_order(plan=self.plan_monthly, confirm=True)
        self.plan_monthly._compute_counts()
        self.assertGreaterEqual(self.plan_monthly.subscription_count, 1)
        self.assertGreaterEqual(self.plan_monthly.item_count, 1)

        sub_action = self.plan_monthly.action_view_subscriptions()
        self.assertEqual(sub_action['res_model'], 'sale.order')
        self.assertEqual(sub_action['context']['default_plan_id'], self.plan_monthly.id)

        item_action = self.plan_monthly.action_view_subscription_items()
        self.assertEqual(item_action['res_model'], 'sale.order.line')

        with self.assertRaises(UserError):
            self.plan_monthly.unlink()

        self.assertEqual(order.plan_id, self.plan_monthly)

    def test_04_partner_template_loyalty_and_auxiliary_models(self):
        """Test res.partner counts, sale.order.template, loyalty.program, move/picking links, and templates."""
        order1 = self._create_subscription_order(partner=self.partner, confirm=True)
        order2 = self._create_subscription_order(partner=self.other_partner, confirm=False)
        (self.partner + self.other_partner)._compute_subscription_count()
        self.assertGreaterEqual(self.partner.subscription_count, 1)
        self.assertEqual(self.other_partner.subscription_count, 1)

        so_tmpl = self.env['sale.order.template'].create({
            'name': 'Annual Subscription Preset',
            'plan_id': self.plan_yearly.id,
            'is_forever': False,
            'duration_value': 2,
            'duration_unit': 'years',
            'template_type': 'quotation',
            'quote_calculator': 'default',
            'is_shared': True,
        })
        self.assertEqual(so_tmpl.plan_id, self.plan_yearly)

        program = self.env['loyalty.program'].create({
            'name': 'Recurring Promo 10%',
            'program_type': 'promo_code',
            'recurring_type': 'limited',
            'recurring_invoices': 3,
            'plan_ids': [Command.set([self.plan_monthly.id])],
            'is_first_time_only': True,
        })
        self.assertEqual(program.recurring_type, 'limited')
        self.assertIn(self.plan_monthly, program.plan_ids)

        wa_tpl = self.env['subscription.whatsapp.template'].create({
            'name': 'Test WA Reminder',
            'body': '<p>Hello {customer_name}, order {subscription_name} is {status_label}.</p>',
        })
        self.assertIn('{customer_name}', wa_tpl.body)

        move = self.env['account.move'].create({
            'move_type': 'out_invoice',
            'partner_id': self.partner.id,
            'subscription_order_id': order1.id,
        })
        self.assertEqual(move.subscription_order_id, order1)
        self.assertEqual(order2.subscription_state, '1_draft')

        warehouse = self.env['stock.warehouse'].search([('company_id', '=', self.company.id)], limit=1)
        picking_type = warehouse.out_type_id
        if picking_type:
            picking = self.env['stock.picking'].create({
                'partner_id': self.partner.id,
                'picking_type_id': picking_type.id,
                'location_id': picking_type.default_location_src_id.id,
                'location_dest_id': self.partner.property_stock_customer.id,
                'subscription_order_id': order1.id,
            })
            self.assertEqual(picking.subscription_order_id, order1)

