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
from odoo.tests.common import TransactionCase


class SubscriptionTestCommon(TransactionCase):
    """Shared fixtures for advanced_subscription_management test suites."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.currency = cls.company.currency_id

        cls.partner = cls.env['res.partner'].create({
            'name': 'Subscription Test Customer',
            'email': 'sub.customer@example.com',
            'phone': '+1 555-234-5678',
            'customer_rank': 1,
        })
        cls.other_partner = cls.env['res.partner'].create({
            'name': 'Other Test Customer',
            'email': 'other.customer@example.com',
            'phone': '+1 555-876-5432',
        })

        cls.income_account = cls.env['account.account'].search([
            ('account_type', '=', 'income'),
            ('company_ids', 'in', cls.company.id),
        ], limit=1)
        cls.sale_journal = cls.env['account.journal'].search([
            ('type', '=', 'sale'),
            ('company_id', '=', cls.company.id),
        ], limit=1)

        cls.product_tmpl = cls.env['product.template'].create({
            'name': 'SaaS Seat Test',
            'type': 'service',
            'recurring_ok': True,
            'prorated_price': True,
            'list_price': 100.0,
        })
        cls.product = cls.product_tmpl.product_variant_id
        if cls.income_account:
            cls.product_tmpl.property_account_income_id = cls.income_account

        cls.product_onetime_tmpl = cls.env['product.template'].create({
            'name': 'One-Time Onboarding Fee',
            'type': 'service',
            'recurring_ok': True,
            'accept_one_time': True,
            'prorated_price': False,
            'list_price': 250.0,
        })
        cls.product_onetime = cls.product_onetime_tmpl.product_variant_id

        cls.product_usage = cls.env['product.product'].create({
            'name': 'API Overage Call',
            'type': 'service',
            'list_price': 2.5,
        })

        cls.product_standard = cls.env['product.product'].create({
            'name': 'Standard Non-Recurring Item',
            'type': 'service',
            'recurring_ok': False,
            'list_price': 40.0,
        })

        cls.plan_monthly = cls.env['subscription.plan'].create({
            'name': 'Pro Monthly Test',
            'code': 'PRO-M-TEST',
            'product_id': cls.product.id,
            'billing_period_value': 1,
            'billing_period_unit': 'months',
            'automatic_closing_days': 15,
            'is_closable': True,
            'is_pausable': True,
            'is_add_products': True,
            'is_renew': True,
            'is_popular': True,
        })
        cls.plan_yearly = cls.env['subscription.plan'].create({
            'name': 'Pro Yearly Test',
            'code': 'PRO-Y-TEST',
            'product_id': cls.product.id,
            'billing_period_value': 1,
            'billing_period_unit': 'years',
            'automatic_closing_days': 30,
        })

        cls.pricelist = cls.env['product.pricelist'].create({
            'name': 'VIP Subscription Pricelist',
            'currency_id': cls.currency.id,
        })

        cls.close_reason = cls.env['subscription.close.reason'].create({
            'name': 'Too Expensive Test',
            'visible_in_portal': True,
            'retention_message': 'Stay with us for a discount.',
            'retention_button_text': 'Book Call',
            'retention_button_link': 'https://example.com',
        })

        cls.demo_provider = cls.env['payment.provider'].search([
            ('company_id', '=', cls.company.id),
        ], limit=1)
        if not cls.demo_provider:
            cls.demo_provider = cls.env['payment.provider'].create({
                'name': 'Test Provider',
                'code': 'none',
                'is_published': True,
                'active': True,
                'company_id': cls.company.id,
            })

        if not cls.demo_provider.journal_id:
            bank_journal = cls.env['account.journal'].search([
                ('type', '=', 'bank'),
                ('company_id', '=', cls.company.id),
            ], limit=1)
            if not bank_journal:
                bank_journal = cls.env['account.journal'].create({
                    'name': 'Test Subscription Bank',
                    'type': 'bank',
                    'code': 'TSBK',
                    'company_id': cls.company.id,
                })
            cls.demo_provider.journal_id = bank_journal.id
        if cls.demo_provider.journal_id and not cls.demo_provider.journal_id.inbound_payment_method_line_ids.filtered(
            lambda line: getattr(line, 'payment_provider_id', False) == cls.demo_provider
        ):
            manual_in = cls.env['account.payment.method'].search([
                ('payment_type', '=', 'inbound'),
                ('code', '=', 'manual'),
            ], limit=1)
            if manual_in:
                cls.env['account.payment.method.line'].create({
                    'name': 'Test Provider Line',
                    'payment_method_id': manual_in.id,
                    'journal_id': cls.demo_provider.journal_id.id,
                    'payment_provider_id': cls.demo_provider.id,
                })

        cls.demo_method = cls.env['payment.method'].with_context(active_test=False).search([
            ('provider_id', '=', cls.demo_provider.id),
            ('code', '=', 'card_test'),
        ], limit=1)
        if not cls.demo_method:
            cls.demo_method = cls.env['payment.method'].create({
                'name': 'Test Card',
                'code': 'card_test',
                'provider_id': cls.demo_provider.id,
                'image': (
                    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwC'
                    'AAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII='
                ),
                'active': True,
            })
        cls.payment_token = cls.env['payment.token'].create({
            'provider_id': cls.demo_provider.id,
            'payment_method_id': cls.demo_method.id,
            'partner_id': cls.partner.id,
            'provider_ref': 'demo-tok-1234',
            'payment_details': 'Demo Card **** 4242',
            'active': True,
        })

    @classmethod
    def _create_subscription_order(
        cls,
        partner=None,
        plan=None,
        product=None,
        qty=2.0,
        price_unit=None,
        confirm=True,
        next_invoice_date=None,
        dunning_plan=None,
        payment_token=None,
    ):
        partner = partner or cls.partner
        plan = plan or cls.plan_monthly
        product = product or cls.product
        vals = {
            'partner_id': partner.id,
            'plan_id': plan.id,
            'pricelist_id': cls.pricelist.id,
            'order_line': [
                Command.create({
                    'product_id': product.id,
                    'name': product.name,
                    'product_uom_qty': qty,
                    'price_unit': price_unit if price_unit is not None else product.list_price,
                })
            ],
        }
        if next_invoice_date is not None:
            vals['next_invoice_date'] = next_invoice_date
        if dunning_plan is not None:
            vals['dunning_plan_id'] = dunning_plan.id
        if payment_token is not None:
            vals['payment_token_id'] = payment_token.id
        order = cls.env['sale.order'].create(vals)
        if confirm:
            order.action_confirm()
            if next_invoice_date is not None:
                order.next_invoice_date = next_invoice_date
        return order