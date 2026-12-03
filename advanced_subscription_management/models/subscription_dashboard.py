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
from datetime import datetime, time
import logging
from dateutil.relativedelta import relativedelta
from odoo import models, api, fields, _

_logger = logging.getLogger(__name__)


class SubscriptionDashboard(models.AbstractModel):
    """Subscription Dashboard abstract model computing high-level MRR, ARR,
    active subscription counts, churn rate, and chart data for the KPI widget."""

    _name = 'subscription.dashboard'
    _description = 'Subscription Dashboard Analytics'

    @api.model
    def _format_time_ago(self, dt):
        """Return a human-readable relative time string for a given UTC datetime."""
        if not dt:
            return ""
        delta_seconds = max(0, int((fields.Datetime.now() - dt).total_seconds()))
        if delta_seconds < 60:
            return _("just now")
        if delta_seconds < 3600:
            minutes = delta_seconds // 60
            return _("%s minute ago") % minutes if minutes == 1 else _("%s minutes ago") % minutes
        if delta_seconds < 86400:
            hours = delta_seconds // 3600
            return _("%s hour ago") % hours if hours == 1 else _("%s hours ago") % hours
        days = delta_seconds // 86400
        return _("%s day ago") % days if days == 1 else _("%s days ago") % days

    @api.model
    def _compute_monthly_snapshot(self, all_subs, month_date):
        """Compute real active count, churn count, ARPU, churn rate, and revenue breakdown for a month."""
        month_start = datetime.combine(month_date.replace(day=1), time.min)
        next_month_start = datetime.combine(month_date.replace(day=1) + relativedelta(months=1), time.min)

        month_active = all_subs.filtered(
            lambda o: (
                o.date_order
                and o.date_order < next_month_start
                and o.subscription_state in ('3_progress', '4_paused', '5_renewed', '6_churn')
                and not (o.subscription_state == '6_churn' and o.write_date and o.write_date < month_start)
            )
        )
        new_orders = month_active.filtered(
            lambda o: o.date_order >= month_start and not o.subscription_id
        )
        existing_orders = month_active.filtered(lambda o: o.date_order < month_start)
        expansion_orders = all_subs.filtered(
            lambda o: (
                o.date_order
                and month_start <= o.date_order < next_month_start
                and o.subscription_state == '7_upsell'
                and o.state in ('sale', 'done')
            )
        )
        churn_orders = all_subs.filtered(
            lambda o: (
                o.subscription_state == '6_churn'
                and o.write_date
                and month_start <= o.write_date < next_month_start
            )
        )

        active_in_month = len(month_active.filtered(
            lambda o: not (o.subscription_state == '6_churn' and o.write_date and o.write_date < next_month_start)
        ))
        churn_in_month = len(churn_orders)
        total_in_month = active_in_month + churn_in_month
        month_mrr = sum(month_active.mapped('mrr_total'))
        return {
            'active_count': active_in_month,
            'new_count': len(month_active.filtered(lambda o: o.date_order >= month_start)),
            'churn_count': churn_in_month,
            'churn_rate': (churn_in_month / total_in_month * 100.0) if total_in_month else 0.0,
            'arpu': (month_mrr / len(month_active)) if month_active else 0.0,
            'existing_mrr': round(sum(existing_orders.mapped('mrr_total')), 2),
            'new_mrr': round(sum(new_orders.mapped('mrr_total')), 2),
            'expansion_mrr': round(sum(expansion_orders.mapped('mrr_total')), 2),
        }

    @api.model
    def get_dashboard_data(self, filter_date='YTD'):
        """Fetch and compute all KPI metrics and chart data for the main dashboard widget."""
        if not self.env.user.has_group('advanced_subscription_management.group_subscription_user'):
            return {'error': _('You do not have permission to access the Subscription Dashboard.')}

        try:
            today = fields.Date.today()
            if filter_date == 'Today':
                start_date = today
            elif filter_date == '7d':
                start_date = today - relativedelta(days=7)
            elif filter_date == '30d':
                start_date = today - relativedelta(days=30)
            elif filter_date == '90d':
                start_date = today - relativedelta(days=90)
            elif filter_date == 'YTD':
                start_date = today.replace(month=1, day=1)
            else:
                start_date = None

            SaleOrder = self.env['sale.order']
            # Active subscriptions are sale.orders in progress or paused state
            active_orders = SaleOrder.search(
                [('is_subscription', '=', True), ('subscription_state', 'in', ['3_progress', '4_paused'])]
            )

            mrr = sum(active_orders.mapped('mrr_total'))
            arr = mrr * 12
            active_count = len(active_orders)
            arpu = mrr / active_count if active_count else 0.0

            churn_domain = [('is_subscription', '=', True), ('subscription_state', '=', '6_churn')]
            if start_date:
                churn_domain.append(('write_date', '>=', start_date))
            churned_count = SaleOrder.search_count(churn_domain)

            total_subs_period = active_count + churned_count
            churn_rate = (churned_count / total_subs_period * 100) if total_subs_period > 0 else 0.0

            plans = self.env['subscription.plan'].search([])
            plan_distribution = []
            for plan in plans:
                orders = active_orders.filtered(lambda o, pid=plan.id: o.plan_id.id == pid)
                if orders:
                    plan_mrr = sum(orders.mapped('mrr_total'))
                    if plan_mrr > 0:
                        plan_distribution.append({'label': plan.name, 'value': round(plan_mrr, 2)})

            all_subs = SaleOrder.search([
                ('is_subscription', '=', True),
                ('subscription_state', 'in', ['3_progress', '4_paused', '5_renewed', '6_churn', '7_upsell']),
            ])

            mrr_growth = []
            for i in range(5, -1, -1):
                month_date = today - relativedelta(months=i)
                month_label = month_date.strftime("%b %Y")
                mrr_record = self.env['subscription.mrr.analysis'].search(
                    [('date', '<=', month_date)], order='date desc', limit=1
                )
                val = mrr_record.mrr_change if mrr_record else 0.0
                mrr_growth.append({'label': month_label, 'value': round(val, 2)})

            # Active Customers Count
            active_partners = active_orders.mapped('partner_id')
            total_customers = len(active_partners)

            # Real 7-month historical sparklines & month-over-month trends
            snapshots_7 = []
            mrr_sparkline = []
            for i in range(6, -1, -1):
                m_date = today - relativedelta(months=i)
                snapshots_7.append(self._compute_monthly_snapshot(all_subs, m_date))
                mrr_rec = self.env['subscription.mrr.analysis'].search(
                    [('date', '<=', m_date)], order='date desc', limit=1
                )
                mrr_sparkline.append(round(mrr_rec.mrr_change if mrr_rec else 0.0, 2))

            arr_sparkline = [round(v * 12, 2) for v in mrr_sparkline]
            active_sparkline = [s['active_count'] for s in snapshots_7]
            churn_sparkline = [round(s['churn_rate'], 2) for s in snapshots_7]
            arpu_sparkline = [round(s['arpu'], 2) for s in snapshots_7]

            prev_mrr = mrr_growth[-2]['value'] if len(mrr_growth) > 1 else mrr
            mrr_trend = round(((mrr - prev_mrr) / prev_mrr * 100) if prev_mrr else (100.0 if mrr else 0.0), 1)
            active_trend = snapshots_7[-1]['new_count'] - snapshots_7[-1]['churn_count']
            churn_trend = round(churn_sparkline[-1] - churn_sparkline[-2], 1)
            prev_arpu = arpu_sparkline[-2]
            arpu_trend = round(((arpu - prev_arpu) / prev_arpu * 100) if prev_arpu else (100.0 if arpu else 0.0), 1)

            # Upcoming Renewals
            upcoming = SaleOrder.search([
                ('is_subscription', '=', True),
                ('subscription_state', 'in', ['3_progress', '4_paused']),
                ('next_invoice_date', '>=', today)
            ], order='next_invoice_date asc', limit=5)

            upcoming_data = []
            for u in upcoming:
                upcoming_data.append({
                    'id': u.id,
                    'name': u.name,
                    'customer': u.partner_id.name,
                    'date': u.next_invoice_date.strftime('%b %d, %Y') if u.next_invoice_date else 'N/A',
                    'amount': round(u.mrr_total, 2)
                })

            # Recent Activity
            recent_domain = [
                ('is_subscription', '=', True),
                ('subscription_state', 'in', ['3_progress', '6_churn', '5_renewed'])
            ]
            if start_date:
                recent_domain.append(('write_date', '>=', start_date))

            recent = SaleOrder.search(recent_domain, order='write_date desc', limit=5)

            recent_data = []
            for r in recent:
                state = r.subscription_state
                if state == '3_progress':
                    msg = _("started %s subscription") % r.plan_id.name if r.plan_id else _("started subscription")
                    color = '#1d9a6c'
                elif state == '6_churn':
                    msg = _("cancelled subscription")
                    color = '#724e5c'
                else:
                    msg = _("renewed subscription")
                    color = '#a97a24'

                recent_data.append({
                    'id': r.id,
                    'customer': r.partner_id.name,
                    'message': msg,
                    'time_ago': self._format_time_ago(r.write_date),
                    'subtitle': _("auto-charge") if r.payment_token_id else "",
                    'amount': round(r.mrr_total or 0.0, 2),
                    'color': color
                })

            # Top Customers
            top_orders = sorted(active_orders, key=lambda x: float(x.mrr_total or 0.0), reverse=True)[:5]

            cadence_bar_colors = ['#B24629', '#27675C', '#724E5C', '#A97A24', '#27675C']
            top_customers_data = []
            max_amt = float(top_orders[0].mrr_total) if top_orders and top_orders[0].mrr_total else 0.0

            for i, t in enumerate(top_orders):
                amt = float(t.mrr_total or 0.0)
                top_customers_data.append({
                    'id': t.partner_id.id,
                    'name': t.partner_id.name,
                    'amount': round(amt, 2),
                    'percent': (amt / max_amt * 100) if max_amt else 0.0,
                    'color': cadence_bar_colors[i % len(cadence_bar_colors)]
                })

            # Recent Payments
            recent_payments_data = []
            if 'account.payment' in self.env:
                payments = self.env['account.payment'].search([
                    ('payment_type', '=', 'inbound'),
                    ('partner_type', '=', 'customer'),
                    ('state', 'in', ['posted'])
                ], order='date desc', limit=5)

                for p in payments:
                    recent_payments_data.append({
                        'id': p.id,
                        'customer': p.partner_id.name,
                        'amount': round(p.amount, 2),
                        'date': p.date.strftime('%b %d, %Y') if p.date else 'N/A',
                        'currency': p.currency_id.symbol or '$'
                    })

            # Determine time window based on filter_date
            months_to_show = 6
            if filter_date in ['Today', '7d', '30d']:
                months_to_show = 2  # Show at least 2 points so lines draw properly
            elif filter_date == '90d':
                months_to_show = 3
            elif filter_date == 'YTD':
                months_to_show = today.month
            elif filter_date == 'All':
                months_to_show = 12

            # 1. Revenue Breakdown & 2. New vs Churned from real monthly records
            revenue_breakdown = []
            new_vs_churned = []
            for i in range(months_to_show - 1, -1, -1):
                month_date = today - relativedelta(months=i)
                month_label = month_date.strftime("%b")
                snap = self._compute_monthly_snapshot(all_subs, month_date)

                revenue_breakdown.append({
                    'label': month_label,
                    'existing': snap['existing_mrr'],
                    'new': snap['new_mrr'],
                    'expansion': snap['expansion_mrr'],
                })
                new_vs_churned.append({
                    'label': month_label,
                    'new': snap['new_count'],
                    'churned': -snap['churn_count'],
                })

            # 3. Dunning Recovery Rate & Queue
            dunning_subs = active_orders.filtered('is_in_dunning')

            dunning_at_risk = 0.0
            failed_payments = 0

            for sub in dunning_subs:
                unpaid_invoices = sub.invoice_ids.filtered(
                    lambda inv: (
                        inv.state == 'posted'
                        and inv.payment_state in ['not_paid', 'partial']
                        and inv.move_type == 'out_invoice'
                    )
                )
                if unpaid_invoices:
                    failed_payments += len(unpaid_invoices)
                    dunning_at_risk += sum(unpaid_invoices.mapped('amount_residual'))

            total_dunned = SaleOrder.search_count([
                ('is_subscription', '=', True),
                ('dunning_plan_id', '!=', False)
            ])
            recovered_subs = SaleOrder.search([
                ('is_subscription', '=', True),
                ('dunning_plan_id', '!=', False),
                ('is_in_dunning', '=', False)
            ])
            recovery_rate = round((len(recovered_subs) / total_dunned * 100), 1) if total_dunned > 0 else 0.0
            dunning_recovered = sum(recovered_subs.mapped('mrr_total'))

            next_retry_dates = dunning_subs.mapped('next_dunning_date')
            next_retry_str = "N/A"
            if next_retry_dates:
                valid_dates = [d for d in next_retry_dates if d]
                if valid_dates:
                    closest_date = min(valid_dates)
                    if closest_date == today:
                        next_retry_str = _("today")
                    else:
                        next_retry_str = closest_date.strftime('%b %d')

            dunning_queue = {
                'at_risk_amount': dunning_at_risk,
                'failed_payments': failed_payments,
                'next_retry': next_retry_str
            }
            recovery_details = {
                'rate': recovery_rate,
                'at_risk': dunning_at_risk,
                'recovered': dunning_recovered
            }

            # Projected next-cycle recurring revenue from active non-paused subscriptions
            forecast_revenue = round(
                sum(active_orders.filtered(lambda o: o.subscription_state == '3_progress').mapped('mrr_total')),
                2,
            )

            # Nav Counts
            subs_count = active_count
            customers_count = self.env['res.partner'].search_count([('customer_rank', '>', 0)])
            invoices_count = self.env['account.move'].search_count([
                ('move_type', 'in', ('out_invoice', 'out_refund', 'out_receipt'))
            ])
            dunning_count = len(dunning_subs)
            plans_count = len(plans)

            return {
                'user_name': self.env.user.name,
                'nav_counts': {
                    'subscriptions': subs_count,
                    'customers': customers_count,
                    'invoices': invoices_count,
                    'dunning': dunning_count,
                    'plans': plans_count
                },
                'kpi': {
                    'total_customers': total_customers,
                    'mrr': round(mrr, 2),
                    'mrr_trend': mrr_trend,
                    'mrr_sparkline': mrr_sparkline,
                    'arr': round(arr, 2),
                    'arr_trend': mrr_trend,
                    'arr_sparkline': arr_sparkline,
                    'active_subscriptions': active_count,
                    'active_trend': active_trend,
                    'active_sparkline': active_sparkline,
                    'churn_rate': round(churn_rate, 2),
                    'churn_trend': churn_trend,
                    'churn_sparkline': churn_sparkline,
                    'arpu': round(arpu, 2),
                    'arpu_trend': arpu_trend,
                    'arpu_sparkline': arpu_sparkline,
                    'forecast_revenue': forecast_revenue,
                },
                'charts': {
                    'plan_distribution': plan_distribution,
                    'mrr_growth': mrr_growth,
                    'revenue_breakdown': revenue_breakdown,
                    'new_vs_churned': new_vs_churned,
                },
                'widgets': {
                    'upcoming_renewals': upcoming_data,
                    'recent_activity': recent_data,
                    'top_customers': top_customers_data,
                    'recent_payments': recent_payments_data,
                    'recovery_rate': recovery_rate,
                    'recovery_details': recovery_details,
                    'dunning_queue': dunning_queue
                }
            }
        except Exception:
            _logger.exception("Failed to compute subscription dashboard data")
            return {'error': _('Unable to load dashboard data. Please contact your administrator.')}
