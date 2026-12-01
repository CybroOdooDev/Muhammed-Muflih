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
import json
import re

from odoo import Command
from odoo.tests.common import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestSubscriptionControllersAndPortal(HttpCase):
    """HTTP integration tests for website pricing, checkout, security tokens, and customer portal routes."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.portal_partner = cls.env['res.partner'].create({
            'name': 'Portal HTTP Customer',
            'email': 'portal.http@example.com',
            'country_id': cls.env.ref('base.us').id,
        })
        cls.portal_user = cls.env['res.users'].create({
            'name': 'Portal HTTP User',
            'login': 'portal_http_sub_user',
            'password': 'portal_http_password',
            'partner_id': cls.portal_partner.id,
            'group_ids': [Command.set([cls.env.ref('base.group_portal').id])],
        })
        cls.other_partner = cls.env['res.partner'].create({
            'name': 'Victim Customer',
            'email': 'victim@example.com',
        })
        cls.product = cls.env['product.product'].create({
            'name': 'HTTP Subscription Plan Product',
            'type': 'service',
            'recurring_ok': True,
            'list_price': 50.0,
        })
        cls.plan = cls.env['subscription.plan'].create({
            'name': 'HTTP Pro Plan',
            'code': 'HTTP-PRO',
            'product_id': cls.product.id,
            'billing_period_value': 1,
            'billing_period_unit': 'months',
            'is_closable': True,
            'is_pausable': True,
            'is_add_products': True,
            'is_renew': True,
            'is_popular': True,
        })
        cls.trial_plan = cls.env['subscription.plan'].create({
            'name': 'HTTP Trial Plan',
            'code': 'HTTP-TRIAL',
            'product_id': cls.product.id,
            'billing_period_value': 1,
            'billing_period_unit': 'months',
            'trial_period_days': 7,
        })
        cls.close_reason = cls.env['subscription.close.reason'].create({
            'name': 'HTTP Close Reason',
            'visible_in_portal': True,
        })

    def test_01_public_pricing_checkout_and_security_guards(self):
        """Verify /subscriptions pricing, checkout JSON-RPC endpoints, and fail-closed public security."""
        res_plans = self.url_open('/subscriptions')
        self.assertEqual(res_plans.status_code, 200)
        self.assertIn(self.plan.name, res_plans.text)

        # Guest checkout creates session draft
        res_checkout = self.url_open(f'/subscriptions/checkout/{self.plan.id}?clear=1')
        self.assertEqual(res_checkout.status_code, 200)

        # JSON-RPC seat update and address save via current guest session
        res_cfg = self.url_open(
            '/subscriptions/checkout/update_config',
            data=json.dumps({'jsonrpc': '2.0', 'params': {'plan_id': self.plan.id, 'seats': 3}}),
            headers={'Content-Type': 'application/json'},
        )
        self.assertEqual(res_cfg.status_code, 200)
        self.assertTrue(res_cfg.json()['result']['success'])

        res_addr = self.url_open(
            '/subscriptions/checkout/save_address',
            data=json.dumps({
                'jsonrpc': '2.0',
                'params': {
                    'plan_id': self.plan.id,
                    'name': 'Guest Buyer',
                    'email': 'guest.buyer@example.com',
                    'street': '100 Main St',
                    'city': 'Austin',
                    'zip_code': '78701',
                    'country_id': self.env.ref('base.us').id,
                    'state_id': '',
                },
            }),
            headers={'Content-Type': 'application/json'},
        )
        self.assertEqual(res_addr.status_code, 200)
        self.assertTrue(res_addr.json()['result']['success'])

        # Coupon validation rejects empty or invalid coupon codes cleanly
        res_coupon = self.url_open(
            '/subscriptions/checkout/validate_coupon',
            data=json.dumps({'jsonrpc': '2.0', 'params': {'plan_id': self.plan.id, 'coupon_code': 'NO_SUCH_CODE'}}),
            headers={'Content-Type': 'application/json'},
        )
        self.assertEqual(res_coupon.status_code, 200)
        self.assertFalse(res_coupon.json()['result']['valid'])

        # Create another partner's draft subscription WITHOUT access_token -> public access must be denied
        victim_order = self.env['sale.order'].create({
            'partner_id': self.other_partner.id,
            'plan_id': self.plan.id,
            'order_line': [Command.create({'product_id': self.product.id, 'product_uom_qty': 1.0, 'price_unit': 50.0})],
        })
        self.assertFalse(victim_order.access_token)

        res_idor_pay = self.url_open(f'/subscriptions/payment/{victim_order.id}', allow_redirects=False)
        self.assertEqual(res_idor_pay.status_code, 303)

        res_idor_succ = self.url_open(f'/subscriptions/success/{victim_order.id}', allow_redirects=False)
        self.assertEqual(res_idor_succ.status_code, 303)
        victim_order.invalidate_recordset()
        self.assertEqual(victim_order.state, 'draft')

        # Unauthenticated email trigger without token must return 403 even when access_token is empty
        res_idor_email = self.url_open(
            f'/subscriptions/api/trigger_emails/{victim_order.id}',
            data=json.dumps({}),
            headers={'Content-Type': 'application/json'},
        )
        self.assertEqual(res_idor_email.status_code, 403)

        # Unpaid order with token still cannot auto-confirm via /subscriptions/success without payment tx
        token = victim_order._portal_ensure_token()
        res_unpaid = self.url_open(
            f'/subscriptions/success/{victim_order.id}?access_token={token}',
            allow_redirects=False,
        )
        self.assertEqual(res_unpaid.status_code, 303)
        victim_order.invalidate_recordset()
        self.assertEqual(victim_order.state, 'draft')

        # Free trial order with valid token confirms cleanly on /subscriptions/success
        trial_order = self.env['sale.order'].create({
            'partner_id': self.other_partner.id,
            'plan_id': self.trial_plan.id,
            'order_line': [Command.create({'product_id': self.product.id, 'product_uom_qty': 1.0, 'price_unit': 50.0, 'discount': 100.0})],
        })
        trial_token = trial_order._portal_ensure_token()
        res_trial_ok = self.url_open(f'/subscriptions/success/{trial_order.id}?access_token={trial_token}')
        self.assertEqual(res_trial_ok.status_code, 200)
        trial_order.invalidate_recordset()
        self.assertEqual(trial_order.state, 'sale')

    def test_02_portal_subscription_management_routes(self):
        """Test authenticated portal subscription list, detail, seat change, pause, resume, upsell, renew, and close."""
        sub = self.env['sale.order'].create({
            'partner_id': self.portal_partner.id,
            'plan_id': self.plan.id,
            'order_line': [Command.create({'product_id': self.product.id, 'product_uom_qty': 2.0, 'price_unit': 50.0})],
        })
        sub.action_confirm()
        sub._generate_recurring_invoice()

        self.authenticate(self.portal_user.login, 'portal_http_password')

        res_list = self.url_open('/my/subscriptions')
        self.assertEqual(res_list.status_code, 200)
        self.assertIn(sub.name, res_list.text)

        res_detail = self.url_open(f'/my/subscription/{sub.id}')
        self.assertEqual(res_detail.status_code, 200)

        match = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', res_detail.text)
        self.assertTrue(match, 'CSRF token should be rendered on portal subscription detail page')
        csrf = match.group(1)

        # Seat upgrade from 2 -> 4 via portal
        res_seats = self.url_open(
            f'/my/subscription/{sub.id}/change_seats',
            data={'csrf_token': csrf, 'line_id': sub.order_line[0].id, 'new_quantity': 4},
        )
        self.assertEqual(res_seats.status_code, 200)
        sub.invalidate_recordset()
        self.assertEqual(sub.order_line[0].product_uom_qty, 4.0)

        # Pause & Resume via HTTP POST
        res_pause = self.url_open(f'/my/subscription/{sub.id}/pause', data={'csrf_token': csrf})
        self.assertEqual(res_pause.status_code, 200)
        sub.invalidate_recordset()
        self.assertEqual(sub.subscription_state, '4_paused')

        res_resume = self.url_open(f'/my/subscription/{sub.id}/resume', data={'csrf_token': csrf})
        self.assertEqual(res_resume.status_code, 200)
        sub.invalidate_recordset()
        self.assertEqual(sub.subscription_state, '3_progress')

        # Portal Upsell & Renew
        res_upsell = self.url_open(f'/my/subscription/{sub.id}/upsell', data={'csrf_token': csrf})
        self.assertEqual(res_upsell.status_code, 200)
        self.assertTrue(self.env['sale.order'].search([('subscription_id', '=', sub.id), ('subscription_state', '=', '7_upsell')]))

        res_renew = self.url_open(f'/my/subscription/{sub.id}/renew', data={'csrf_token': csrf})
        self.assertEqual(res_renew.status_code, 200)
        self.assertTrue(self.env['sale.order'].search([('subscription_id', '=', sub.id), ('subscription_state', '=', '2_renewal')]))

        # Portal Cancel -> sets churned, then Close Signature page & accept signature
        res_cancel = self.url_open(
            f'/my/subscription/{sub.id}/cancel',
            data={'csrf_token': csrf, 'close_reason_id': self.close_reason.id},
        )
        self.assertEqual(res_cancel.status_code, 200)
        sub.invalidate_recordset()
        self.assertEqual(sub.subscription_state, '6_churn')

        sub._portal_ensure_token()
        res_sig = self.url_open(f'/my/subscription/{sub.id}/close_signature?access_token={sub.access_token}')
        self.assertEqual(res_sig.status_code, 200)

        res_sig_accept = self.url_open(
            f'/my/subscription/{sub.id}/close_signature/accept',
            data=json.dumps({
                'jsonrpc': '2.0',
                'params': {
                    'access_token': sub.access_token,
                    'name': 'Portal Signer',
                    'signature': 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==',
                },
            }),
            headers={'Content-Type': 'application/json'},
        )
        self.assertEqual(res_sig_accept.status_code, 200)
        self.assertTrue(res_sig_accept.json()['result'].get('force_refresh'))
        sub.invalidate_recordset()
        self.assertEqual(sub.close_signed_by, 'Portal Signer')
