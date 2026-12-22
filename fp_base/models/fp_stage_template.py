# Part of Food Processing ERP Suite. See LICENSE file for full copyright and licensing details.
from odoo import fields, models


class FpStageTemplate(models.Model):
    _name = 'fp.stage.template'
    _inherit = ['fp.master']
    _description = 'Process Stage Template'

    parameter_ids = fields.Many2many(
        'fp.qc.parameter', 'fp_stage_template_parameter_rel', 'stage_id', 'parameter_id',
        string='Parameters to record',
    )

    _code_uniq = models.Constraint('unique(code)', "The stage template code must be unique.")
