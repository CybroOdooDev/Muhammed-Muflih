# Part of Food Processing ERP Suite. See LICENSE file for full copyright and licensing details.
from datetime import timedelta

import pytz

from odoo import api, fields, models


class FpWorkShift(models.Model):
    _inherit = 'fp.work.shift'

    net_hours = fields.Float(
        string='Hours',
        compute='_compute_net_hours',
        store=True,
        help="Total shift duration calculated automatically from start and end times.",
    )

    @api.depends('start_time', 'end_time')
    def _compute_net_hours(self):
        for shift in self:
            if shift.end_time > shift.start_time:
                shift.net_hours = round(shift.end_time - shift.start_time, 2)
            elif shift.end_time < shift.start_time:
                shift.net_hours = round((24.0 - shift.start_time) + shift.end_time, 2)
            else:
                shift.net_hours = 0.0

    def _fp_shift_window(self, day, tz=None):
        """Return (start_utc_naive, end_utc_naive) for this shift on ``day``."""
        self.ensure_one()
        tz = tz or pytz.timezone(self.env.user.tz or 'UTC')
        start_dt = self._fp_start_datetime(day, tz)
        end_dt = start_dt + timedelta(hours=self.net_hours)
        return start_dt, end_dt

