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

from odoo import fields, models


class RemUnitBlockWizard(models.TransientModel):
    _name = 'rem.unit.block.wizard'
    _description = 'Block Unit Wizard'

    unit_id = fields.Many2one('rem.unit', required=True)
    reason = fields.Char(string='Reason for Blocking', required=True)

    def action_apply_block(self):
        self.ensure_one()
        self.unit_id.write({
            'is_blocked': True,
            'block_reason': self.reason,
        })
        self.unit_id.message_post(
            body=self.env._("Unit blocked. Reason: %s", self.reason)
        )
        return {'type': 'ir.actions.act_window_close'}
