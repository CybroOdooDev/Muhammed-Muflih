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
from datetime import date
from unittest.mock import patch
from dateutil.relativedelta import relativedelta

from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests.common import tagged

from .common import SubscriptionTestCommon


@tagged('post_install', '-at_install')
class TestSubscriptionLifecycleAndBilling(SubscriptionTestCommon):
    """High-coverage unit tests for subscription orders, pricing, proration, usage, lifecycle, and invoicing."""

    def test_01_default_plan_and_mrr_normalization_and_pricing_matrix(self):
        """Test _default_plan_id, _compute_mrr_totals across all 7 periods, pricing rules, and onchanges."""
        SaleOrder = self.env['sale.order']
        self.assertFalse(SaleOrder._default_plan_id())
        default_id = SaleOrder.with_context(default_plan_id=True)._default_plan_id()
        self.assertTrue(default_id)

        # Configure plan + pricelist matrix and non-pricelist fallback pricing
        self.env['subscription.plan.pricing'].create([
            {
                'plan_id': self.plan_monthly.id,
                'product_template_id': self.product_tmpl.id,
                'pricelist_id': self.pricelist.id,
                'price': 80.0,
            },
            {
                'plan_id': self.plan_yearly.id,
                'product_template_id': self.product_tmpl.id,
                'price': 960.0,
            },
        ])

        order = SaleOrder.create({
            'partner_id': self.partner.id,
            'plan_id': self.plan_monthly.id,
            'pricelist_id': self.pricelist.id,
            'order_line': [
                Command.create({'product_id': self.product.id, 'product_uom_qty': 1.0}),
                Command.create({'product_id': self.product_standard.id, 'product_uom_qty': 1.0, 'price_unit': 40.0}),
            ],
        })
        order.order_line._compute_price_unit()
        order.order_line[0]._onchange_product_id_subscription()
        order._onchange_plan_id()
        self.assertEqual(order.order_line[0].price_unit, 80.0)
        self.assertTrue(order.is_subscription)
        self.assertAlmostEqual(order.mrr_total, 80.0)
        self.assertAlmostEqual(order.non_recurring_total, 40.0)

        # Create plans for every remaining billing period to verify all MRR normalization factors
        Plan = self.env['subscription.plan']
        p_daily = Plan.create({'name': 'D', 'product_id': self.product.id, 'billing_period_value': 1, 'billing_period_unit': 'days'})
        p_weekly = Plan.create({'name': 'W', 'product_id': self.product.id, 'billing_period_value': 1, 'billing_period_unit': 'weeks'})
        p_quarter = Plan.create({'name': 'Q', 'product_id': self.product.id, 'billing_period_value': 3, 'billing_period_unit': 'months'})
        p_semi = Plan.create({'name': 'S', 'product_id': self.product.id, 'billing_period_value': 6, 'billing_period_unit': 'months'})
        p_custom = Plan.create({'name': 'C', 'product_id': self.product.id, 'billing_period_value': 15, 'billing_period_unit': 'days'})

        expected_factors = [
            (p_daily, 100.0 * 30.0),
            (p_weekly, 100.0 * 4.33),
            (p_quarter, 100.0 / 3.0),
            (p_semi, 100.0 / 6.0),
            (self.plan_yearly, 100.0 / 12.0),
            (p_custom, 100.0 * (30.0 / 15.0)),
        ]
        orders = SaleOrder
        for plan, expected_mrr in expected_factors:
            sub = self._create_subscription_order(plan=plan, price_unit=100.0, qty=1.0, confirm=False)
            self.assertAlmostEqual(sub.mrr_total, expected_mrr, places=2)
            orders |= sub
        orders._compute_mrr_totals()

        # Order without plan falls back to raw subtotal
        no_plan_order = SaleOrder.create({
            'partner_id': self.partner.id,
            'order_line': [Command.create({'product_id': self.product.id, 'product_uom_qty': 1.0, 'price_unit': 50.0})],
        })
        self.assertAlmostEqual(no_plan_order.mrr_total, 50.0)

    def test_02_validation_cancel_trial_pause_resume_and_wizards(self):
        """Test quotation send/confirm validation, cancel rules, pause/resume multi-recordsets, and wizards."""
        # Plan present without recurring line raises UserError on send and confirm
        invalid_sub = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'plan_id': self.plan_monthly.id,
            'order_line': [Command.create({'product_id': self.product_standard.id, 'product_uom_qty': 1.0})],
        })
        with self.assertRaises(UserError):
            invalid_sub.action_quotation_send()
        with self.assertRaises(UserError):
            invalid_sub.action_confirm()

        # Cancelling draft quotation sets 9_cancel
        draft_sub = self._create_subscription_order(confirm=False)
        draft_sub._action_cancel()
        self.assertEqual(draft_sub.subscription_state, '9_cancel')

        # Cancelling confirmed uninvoiced subscription sets 6_churn
        uninvoiced_sub = self._create_subscription_order(confirm=True)
        uninvoiced_sub._action_cancel()
        self.assertEqual(uninvoiced_sub.subscription_state, '6_churn')

        # Multi-recordset action_reopen restores churned records to 3_progress
        (uninvoiced_sub + draft_sub).action_reopen()
        self.assertEqual(uninvoiced_sub.subscription_state, '3_progress')
        self.assertEqual(draft_sub.subscription_state, '9_cancel')

        # Multi-recordset pause and resume
        second_sub = self._create_subscription_order(confirm=True)
        batch = uninvoiced_sub + second_sub
        batch.action_pause()
        self.assertEqual(uninvoiced_sub.subscription_state, '4_paused')
        self.assertEqual(second_sub.subscription_state, '4_paused')
        batch.action_resume()
        self.assertEqual(uninvoiced_sub.subscription_state, '3_progress')
        self.assertEqual(second_sub.subscription_state, '3_progress')

        # Change Plan wizard
        change_wiz = self.env['subscription.change.plan'].create({
            'sale_order_id': uninvoiced_sub.id,
            'plan_id': self.plan_yearly.id,
        })
        res = change_wiz.action_change_plan()
        self.assertEqual(res['type'], 'ir.actions.act_window_close')
        self.assertEqual(uninvoiced_sub.plan_id, self.plan_yearly)

        # Close wizard
        close_action = uninvoiced_sub.action_close()
        self.assertEqual(close_action['res_model'], 'subscription.close')
        close_wiz = self.env['subscription.close'].create({
            'sale_order_id': uninvoiced_sub.id,
            'close_reason_id': self.close_reason.id,
            'notes': 'Customer switched tier',
        })
        close_wiz.action_close()
        self.assertEqual(uninvoiced_sub.subscription_state, '6_churn')
        self.assertEqual(uninvoiced_sub.close_reason_id, self.close_reason)

    def test_03_upsell_and_renewal_and_cancel_invoiced_guards(self):
        """Test upsell, renewal, alternative renewal cancellation, error guards, and smart buttons."""
        sub = self._create_subscription_order(confirm=True, next_invoice_date=fields.Date.today())
        self.assertIsNone(sub.action_view_parent())

        # Before invoicing, upsell & renew must raise UserError
        with self.assertRaises(UserError):
            sub.action_upsell()
        with self.assertRaises(UserError):
            sub.action_renew()

        # Generate invoice -> cancelling an invoiced subscription must raise UserError
        inv = sub._generate_recurring_invoice()
        self.assertTrue(inv)
        with self.assertRaises(UserError):
            sub._action_cancel()

        # Upsell flow (line 424 action_upsell creates 7_upsell; confirm merges back to parent)
        upsell_act = sub.action_upsell()
        upsell = self.env['sale.order'].browse(upsell_act['res_id'])
        self.assertEqual(upsell.subscription_state, '7_upsell')
        self.assertEqual(upsell.action_view_parent()['res_id'], sub.id)
        upsell.write({
            'order_line': [
                Command.create({
                    'product_id': self.product.id,
                    'name': 'Additional Seat Upsell',
                    'product_uom_qty': 1.0,
                    'price_unit': 90.0,
                })
            ]
        })
        sub._compute_upsell_count()
        self.assertEqual(sub.upsell_count, 1)
        view_upsells_act = sub.action_view_upsells()
        self.assertEqual(view_upsells_act['res_id'], upsell.id)

        initial_line_count = len(sub.order_line)
        upsell.action_confirm()
        self.assertGreater(len(sub.order_line), initial_line_count)

        # Renewal flow with two renewals + non-recurring line stripped
        sub_for_renew = self._create_subscription_order(confirm=True, next_invoice_date=fields.Date.today())
        sub_for_renew.write({
            'order_line': [Command.create({'product_id': self.product_standard.id, 'product_uom_qty': 1.0})],
        })
        with self.assertRaises(UserError):
            # Confirmation of renewal on uninvoiced parent also fails in _confirm_renewal
            bad_renew = sub_for_renew.copy({
                'subscription_state': '2_renewal',
                'subscription_id': sub_for_renew.id,
                'state': 'draft',
            })
            bad_renew.action_confirm()

        sub_for_renew._generate_recurring_invoice()
        renew_act1 = sub_for_renew.action_renew()
        renew1 = self.env['sale.order'].browse(renew_act1['res_id'])
        renew_act2 = sub_for_renew.action_renew()
        renew2 = self.env['sale.order'].browse(renew_act2['res_id'])

        # Non-recurring product must be stripped on renewal order
        self.assertFalse(renew1.order_line.filtered(lambda line: line.product_id == self.product_standard))
        sub_for_renew._compute_renewal_count()
        self.assertEqual(sub_for_renew.renewal_count, 2)
        self.assertEqual(sub_for_renew.action_view_renewals()['res_model'], 'sale.order')
        self.assertEqual(sub_for_renew.action_view_mrr()['res_model'], 'subscription.mrr.breakdown')
        self.assertEqual(sub_for_renew.action_open_subscription_history()['res_model'], 'sale.order')

        # Renewal starting before parent's next_invoice_date must fail
        renew1.next_invoice_date = sub_for_renew.next_invoice_date - relativedelta(days=1)
        with self.assertRaises(UserError):
            renew1.action_confirm()

        # Valid renewal confirms renew1, cancels renew2, and sets parent to 5_renewed
        renew1.next_invoice_date = sub_for_renew.next_invoice_date
        renew1.action_confirm()
        self.assertEqual(sub_for_renew.subscription_state, '5_renewed')
        self.assertEqual(renew1.subscription_state, '3_progress')
        self.assertEqual(renew2.state, 'cancel')

        # Already renewed parent cannot be renewed again
        renew3 = sub_for_renew.copy({
            'subscription_state': '2_renewal',
            'subscription_id': sub_for_renew.id,
            'next_invoice_date': sub_for_renew.next_invoice_date,
            'state': 'draft',
        })
        with self.assertRaises(UserError):
            renew3.action_confirm()

    def test_04_seats_proration_usage_ramps_trials_and_recurring_invoicing(self):
        """Test action_change_seats, preview, ramps, align proration, one-time items, usage, loyalty, and tokens."""
        sales_tax = self.env['account.tax'].create({
            'name': 'Sub Tax 10%',
            'amount': 10.0,
            'type_tax_use': 'sale',
        })
        self.product_tmpl.taxes_id = [Command.set([sales_tax.id])]
        self.product_usage.taxes_id = [Command.set([sales_tax.id])]

        plan_ramp_align = self.env['subscription.plan'].create({
            'name': 'Aligned Ramp Monthly',
            'product_id': self.product.id,
            'billing_period_value': 1,
            'billing_period_unit': 'months',
            'align_to_period_start': True,
            'ramp_ids': [
                Command.create({'start_cycle': 1, 'end_cycle': 1, 'price_unit': 60.0}),
                Command.create({'start_cycle': 2, 'end_cycle': 5, 'price_unit': 120.0}),
            ],
        })
        mid_month = date(2026, 12, 15)
        sub = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'plan_id': plan_ramp_align.id,
            'order_line': [
                Command.create({
                    'product_id': self.product.id,
                    'product_uom_qty': 2.0,
                    'price_unit': 100.0,
                    'discount': 10.0,
                    'tax_ids': [Command.set([sales_tax.id])],
                }),
                Command.create({
                    'product_id': self.product_onetime.id,
                    'product_uom_qty': 1.0,
                    'price_unit': 250.0,
                }),
            ],
        })
        sub.action_confirm()
        sub.next_invoice_date = mid_month

        # Add unbilled usage + proration via action_change_seats
        usage = self.env['subscription.usage'].create({
            'subscription_order_id': sub.id,
            'product_id': self.product_usage.id,
            'quantity': 4.0,
            'description': 'Extra API Calls',
        })
        line = sub.order_line[0]
        self.assertFalse(sub.action_change_seats(0, 5.0))
        self.assertTrue(sub.action_change_seats(line.id, 2.0))  # No diff -> no proration created
        future_next = fields.Date.today() + relativedelta(days=10)
        sub.next_invoice_date = future_next
        self.assertTrue(sub.action_change_seats(line.id, 5.0))
        self.assertEqual(line.product_uom_qty, 5.0)
        prorations = self.env['subscription.proration'].search([('subscription_order_id', '=', sub.id)])
        self.assertTrue(prorations)

        # Reset next_invoice_date to mid-month so cycle 1 aligned proration triggers cleanly
        sub.next_invoice_date = mid_month
        preview = sub._preview_next_invoice()
        self.assertGreater(preview['grand_total'], 0.0)
        self.assertGreater(preview['tax_amount'], 0.0)
        self.assertTrue(any('Extra API Calls' in item['product_name'] for item in preview['lines']))

        # Cycle 1 invoice via _create_invoices (overrides standard SO invoicing for 3_progress subscriptions)
        inv1 = sub._create_invoices()
        self.assertEqual(len(inv1), 1)
        self.assertTrue(usage.billed)
        self.assertTrue(all(proro.invoiced for proro in prorations))
        self.assertEqual(sub.subscription_cycle, 2)

        # Cycle 2 preview + invoice skips billed one-time product and applies Cycle 2 ramp price (120.0)
        preview2 = sub._preview_next_invoice()
        self.assertFalse(any(item['product_name'] == self.product_onetime.display_name for item in preview2['lines']))
        inv2 = sub._generate_recurring_invoice()
        self.assertEqual(line.price_unit, 120.0)
        self.assertTrue(inv2)

        # Test loyalty rewards filtering across cycles (first / limited / forever)
        prog_first = self.env['loyalty.program'].create({'name': 'First Cycle Promo', 'recurring_type': 'first'})
        prog_limited = self.env['loyalty.program'].create({'name': 'Limited Cycle Promo', 'recurring_type': 'limited', 'recurring_invoices': 2})
        rew_first = self.env['loyalty.reward'].create({'program_id': prog_first.id, 'discount': 10.0, 'discount_mode': 'percent', 'discount_applicability': 'order'})
        rew_limited = self.env['loyalty.reward'].create({'program_id': prog_limited.id, 'discount': 5.0, 'discount_mode': 'percent', 'discount_applicability': 'order'})
        sub.write({
            'order_line': [
                Command.create({'product_id': prog_first.reward_ids[0].discount_line_product_id.id if prog_first.reward_ids[0].discount_line_product_id else self.product.id, 'product_uom_qty': 1.0, 'price_unit': -10.0, 'is_reward_line': True, 'reward_id': rew_first.id}),
                Command.create({'product_id': prog_limited.reward_ids[0].discount_line_product_id.id if prog_limited.reward_ids[0].discount_line_product_id else self.product.id, 'product_uom_qty': 1.0, 'price_unit': -5.0, 'is_reward_line': True, 'reward_id': rew_limited.id}),
            ]
        })
        sub.subscription_cycle = 3
        prev3 = sub._preview_next_invoice()
        self.assertEqual(prev3['discount_amount'], line.price_unit * line.product_uom_qty * 0.10)
        sub._generate_recurring_invoice()

        # Trial plan with mail template + token charging + PaymentTransaction._post_process
        inv_mail_tpl = self.env['mail.template'].create({
            'name': 'Test Recurring Invoice Email',
            'model_id': self.env.ref('account.model_account_move').id,
            'subject': 'Invoice {{ object.name }}',
            'email_to': '{{ object.partner_id.email or "" }}',
            'body_html': '<p>Recurring invoice attached.</p>',
        })
        plan_trial = self.env['subscription.plan'].create({
            'name': 'Trial Plan',
            'product_id': self.product.id,
            'trial_period_days': 14,
            'billing_period_value': 1,
            'billing_period_unit': 'months',
            'invoice_mail_template_id': inv_mail_tpl.id,
        })
        sub_trial = self._create_subscription_order(plan=plan_trial, confirm=False, payment_token=self.payment_token)
        sub_trial.order_line[0].discount = 100.0
        sub_trial.action_confirm()
        self.assertEqual(sub_trial.next_invoice_date, fields.Date.today() + relativedelta(days=14))

        def _fake_send_done(tx_self):
            tx_self.with_context(payment_safe_write=True)._set_done()

        with patch.object(type(self.env['payment.transaction']), '_send_payment_request', _fake_send_done):
            inv_trial = sub_trial._generate_recurring_invoice()
        self.assertTrue(inv_trial)
        self.assertEqual(sub_trial.order_line[0].discount, 0.0)

        # PaymentTransaction._post_process assigns token_id onto un-tokenized subscription
        sub_notok = self._create_subscription_order(confirm=True)
        tx = self.env['payment.transaction'].create({
            'amount': 100.0,
            'currency_id': self.currency.id,
            'partner_id': self.partner.id,
            'provider_id': self.demo_provider.id,
            'payment_method_id': self.demo_method.id,
            'token_id': self.payment_token.id,
            'state': 'done',
            'sale_order_ids': [Command.set([sub_notok.id])],
        })
        tx.with_context(payment_safe_write=True)._post_process()
        self.assertEqual(sub_notok.payment_token_id, self.payment_token)

