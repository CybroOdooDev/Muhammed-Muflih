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
from unittest.mock import MagicMock, patch
from dateutil.relativedelta import relativedelta
import requests

from odoo import Command, fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests.common import tagged

from .common import SubscriptionTestCommon


@tagged('post_install', '-at_install')
class TestSubscriptionDunningDashboardAndReports(SubscriptionTestCommon):
    """Tests for dunning plans, UltraMsg config, crons, WhatsApp notifications, dashboard KPIs, and SQL reports."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.wa_template = cls.env['subscription.whatsapp.template'].create({
            'name': 'Overdue Notice Template',
            'body': '<p>Hi {customer_name}, sub {subscription_name} due {invoice_amount} {invoice_currency} ({status_label}).</p>',
        })
        cls.mail_template = cls.env.ref(
            'advanced_subscription_management.email_template_subscription_dunning',
            raise_if_not_found=False,
        )
        cls.dunning_plan = cls.env['subscription.dunning.plan'].create({
            'name': 'Standard Test Dunning',
            'line_ids': [
                Command.create({
                    'delay_days': 0,
                    'action_type': 'none',
                    'send_whatsapp': True,
                    'whatsapp_template_id': cls.wa_template.id,
                    'mail_template_id': cls.mail_template.id if cls.mail_template else False,
                }),
                Command.create({
                    'delay_days': 3,
                    'action_type': 'pause',
                    'send_whatsapp': True,
                    'whatsapp_template_id': cls.wa_template.id,
                }),
                Command.create({
                    'delay_days': 7,
                    'action_type': 'block',
                    'send_whatsapp': True,
                }),
                Command.create({
                    'delay_days': 12,
                    'action_type': 'close',
                    'send_whatsapp': True,
                }),
            ],
        })

    def test_01_dunning_plan_display_name_and_constraint(self):
        """Test _compute_display_name and non-negative delay_days constraint on dunning lines."""
        lines = self.dunning_plan.line_ids.sorted('delay_days')
        self.assertEqual(lines[0].display_name, 'Day 0: No Action')
        self.assertEqual(lines[1].display_name, 'Day 3: Pause Subscription')
        self.assertEqual(lines[2].display_name, 'Day 7: Block Subscription')
        self.assertEqual(lines[3].display_name, 'Day 12: Cancel Subscription')

        with self.assertRaises(ValidationError):
            self.env['subscription.dunning.plan.line'].create({
                'plan_id': self.dunning_plan.id,
                'delay_days': -1,
                'action_type': 'none',
            })

    def test_02_ultramsg_config_test_and_confirm_branches(self):
        """Test UltraMsg configuration connection checks across success, JSON error, HTTP error, and exception."""
        Config = self.env['subscription.whatsapp.config']
        cfg_empty = Config.new({
            'name': 'Empty WA Config',
            'instance_id': False,
            'token': 'tok',
        })
        with self.assertRaises(UserError):
            cfg_empty.action_test_and_confirm()

        cfg = Config.create({
            'name': 'Live Test WA Config',
            'instance_id': 'instance999999',
            'token': 'secret_token',
            'is_active': True,
        })

        # 1. API returns JSON error
        mock_err = MagicMock(status_code=200)
        mock_err.json.return_value = {'error': 'Invalid instance'}
        with patch('odoo.addons.advanced_subscription_management.models.res_config_settings.requests.get', return_value=mock_err):
            with self.assertRaises(UserError):
                cfg.action_test_and_confirm()

        # 2. HTTP 500 with non-JSON body
        mock_500 = MagicMock(status_code=500, text='Internal Server Error')
        mock_500.json.side_effect = ValueError('bad json')
        with patch('odoo.addons.advanced_subscription_management.models.res_config_settings.requests.get', return_value=mock_500):
            with self.assertRaises(UserError):
                cfg.action_test_and_confirm()

        # 3. Network RequestException
        with patch(
            'odoo.addons.advanced_subscription_management.models.res_config_settings.requests.get',
            side_effect=requests.exceptions.Timeout('timeout'),
        ):
            with self.assertRaises(UserError):
                cfg.action_test_and_confirm()

        # 4. Success -> transitions to confirmed & get_config finds active record
        mock_ok = MagicMock(status_code=200)
        mock_ok.json.return_value = {'status': {'accountStatus': {'status': 'authenticated'}}}
        with patch('odoo.addons.advanced_subscription_management.models.res_config_settings.requests.get', return_value=mock_ok):
            cfg.action_test_and_confirm()
        self.assertEqual(cfg.state, 'confirmed')
        self.assertEqual(Config.get_config(), cfg)

    def test_03_whatsapp_notification_simulation_and_live_responses(self):
        """Test _send_whatsapp_notification simulation fallback, clean digits, HTTP outcomes, and error catch."""
        order = self._create_subscription_order(confirm=True)
        # Deactivate any existing configs -> triggers chatter simulation fallback
        self.env['subscription.whatsapp.config'].search([]).write({'is_active': False})
        order._send_whatsapp_notification('Test simulation message')
        self.assertIn('WhatsApp Simulation', order.message_ids[0].body)

        # Activate UltraMsg config and mock requests.post
        self.env['subscription.whatsapp.config'].create({
            'name': 'WA Post Config',
            'instance_id': 'instance111',
            'token': 'tok111',
            'is_active': True,
        })
        mock_sent = MagicMock(status_code=200)
        mock_sent.json.return_value = {'sent': 'true', 'id': 123}
        with patch('odoo.addons.advanced_subscription_management.models.sale_order.requests.post', return_value=mock_sent):
            order._send_whatsapp_notification('Msg 1')
        self.assertIn('successfully sent', order.message_ids[0].body)

        mock_api_err = MagicMock(status_code=200, text='{"error":"bad token"}')
        mock_api_err.json.return_value = {'error': 'bad token'}
        with patch('odoo.addons.advanced_subscription_management.models.sale_order.requests.post', return_value=mock_api_err):
            order._send_whatsapp_notification('Msg 2')
        self.assertIn('UltraMsg responded with error', order.message_ids[0].body)

        mock_http_fail = MagicMock(status_code=403, text='Forbidden')
        with patch('odoo.addons.advanced_subscription_management.models.sale_order.requests.post', return_value=mock_http_fail):
            order._send_whatsapp_notification('Msg 3')
        self.assertIn('Failed to send WhatsApp message', order.message_ids[0].body)

        with patch(
            'odoo.addons.advanced_subscription_management.models.sale_order.requests.post',
            side_effect=RuntimeError('socket closed'),
        ):
            order._send_whatsapp_notification('Msg 4')
        self.assertIn('Error sending WhatsApp message', order.message_ids[0].body)

        # Partner with neither mobile nor phone returns cleanly without exception
        no_phone_partner = self.env['res.partner'].create({'name': 'No Phone Customer'})
        order_np = self._create_subscription_order(partner=no_phone_partner, confirm=True)
        order_np._send_whatsapp_notification('Should be skipped')

    def test_04_cron_billing_and_dunning_stages_and_smart_retry(self):
        """Test _cron_generate_invoices, _cron_recurring_billing, and all _cron_dunning_and_retry stage actions."""
        today = fields.Date.today()
        sub = self._create_subscription_order(
            confirm=True,
            next_invoice_date=today - relativedelta(days=1),
            dunning_plan=self.dunning_plan,
        )
        # Deactivate WA configs so simulation logs safely without external HTTP calls
        self.env['subscription.whatsapp.config'].search([]).write({'is_active': False})

        # Run cron recurring billing (calls _cron_generate_invoices)
        self.env['sale.order']._cron_recurring_billing()
        self.assertTrue(sub.invoice_ids)
        self.assertTrue(sub.is_in_dunning)

        inv = sub.invoice_ids.sorted('id', reverse=True)[0]

        # Day 0 stage -> no state change
        sub.next_dunning_date = today
        self.env['sale.order']._cron_dunning_and_retry()
        self.assertEqual(sub.subscription_state, '3_progress')

        # Backdate invoice due date by 3 days -> Pause stage
        inv.write({'invoice_date_due': today - relativedelta(days=3)})
        sub.next_dunning_date = today
        self.env['sale.order']._cron_dunning_and_retry()
        self.assertEqual(sub.subscription_state, '4_paused')

        # Backdate invoice due date by 7 days -> Block stage (with fallback WhatsApp template)
        inv.write({'invoice_date_due': today - relativedelta(days=7)})
        sub.next_dunning_date = today
        self.env['sale.order']._cron_dunning_and_retry()
        self.assertEqual(sub.subscription_state, '8_blocked')

        # Backdate invoice due date by 12 days -> Close stage (churn)
        inv.write({'invoice_date_due': today - relativedelta(days=12)})
        sub.next_dunning_date = today
        self.env['sale.order']._cron_dunning_and_retry()
        self.assertEqual(sub.subscription_state, '6_churn')

        # Automatic closing days exceeded (15 days on plan_monthly)
        sub_auto = self._create_subscription_order(
            confirm=True,
            next_invoice_date=today,
            dunning_plan=self.dunning_plan,
        )
        inv_auto = sub_auto._generate_recurring_invoice()
        inv_auto.write({'invoice_date_due': today - relativedelta(days=20)})
        sub_auto.next_dunning_date = today
        self.env['sale.order']._cron_dunning_and_retry()
        self.assertEqual(sub_auto.subscription_state, '6_churn')
        self.assertFalse(sub_auto.is_in_dunning)

        # Smart retry success recovers subscription from dunning
        sub_retry = self._create_subscription_order(
            confirm=True,
            next_invoice_date=today,
            dunning_plan=self.dunning_plan,
        )
        inv_retry = sub_retry._generate_recurring_invoice()
        inv_retry.write({'invoice_date_due': today - relativedelta(days=3)})
        sub_retry.write({'payment_token_id': self.payment_token.id, 'next_dunning_date': today})

        def _fake_send_req(tx_self):
            tx_self.with_context(payment_safe_write=True)._set_done()

        with patch.object(type(self.env['payment.transaction']), '_send_payment_request', _fake_send_req):
            self.env['sale.order']._cron_dunning_and_retry()
        self.assertFalse(sub_retry.is_in_dunning)

        # Paid invoice clears dunning when no unpaid invoices remain
        sub_clear = self._create_subscription_order(
            confirm=True,
            next_invoice_date=today,
            dunning_plan=self.dunning_plan,
        )
        sub_clear.write({'is_in_dunning': True, 'next_dunning_date': today})
        self.env['sale.order']._cron_dunning_and_retry()
        self.assertFalse(sub_clear.is_in_dunning)

    def test_05_dashboard_kpis_all_filters_and_sql_reports(self):
        """Test SubscriptionDashboard.get_dashboard_data across all filters and query all SQL report views."""
        today = fields.Date.today()
        sub_active = self._create_subscription_order(confirm=True, next_invoice_date=today + relativedelta(days=5), dunning_plan=self.dunning_plan)
        inv = sub_active._generate_recurring_invoice()
        inv.write({'invoice_date_due': today - relativedelta(days=2)})
        sub_active.next_dunning_date = today + relativedelta(days=2)

        sub_churn = self._create_subscription_order(confirm=True)
        sub_churn._action_close_confirm(close_reason_id=self.close_reason.id, notes='No longer needed')

        dashboard = self.env['subscription.dashboard']
        for flt in ('Today', '7d', '30d', '90d', 'YTD', 'All', '6M'):
            data = dashboard.get_dashboard_data(filter_date=flt)
            self.assertNotIn('error', data)
            self.assertIn('kpi', data)
            self.assertIn('charts', data)
            self.assertIn('widgets', data)
            self.assertGreater(data['kpi']['mrr'], 0)
            self.assertGreater(data['kpi']['arr'], 0)

        # Verify SQL reporting views execute cleanly
        for report_model in (
            'subscription.mrr.breakdown',
            'subscription.mrr.analysis',
            'subscription.analysis.report',
            'subscription.retention.analysis',
        ):
            recs = self.env[report_model].search([], limit=10)
            self.assertIsNotNone(recs)

