# Part of Food Processing ERP Suite. See LICENSE file for full copyright and licensing details.
from odoo import api, fields, models
from odoo.exceptions import ValidationError



class FpCertificationScheme(models.Model):
    """A certification standard a company can hold: FSSC 22000, ISO 22000, HACCP, Organic, Halal..."""

    _name = 'fp.certification.scheme'
    _inherit = ['fp.master']
    _description = 'Certification Scheme'

    owner = fields.Char(string='Standard owner', help="e.g. Foundation FSSC, ISO, USDA NOP.")
    validity_months = fields.Integer(
        string='Usual validity (months)', default=36,
        help="Proposes the expiry date of a new certificate of this scheme.")
    mark_id = fields.Many2one(
        'fp.dietary.mark', string='Label mark', ondelete='set null',
        help="Mark this certification allows on the label, if any.")
    # Defaults copied to a certificate when this scheme is selected on it.
    authority = fields.Char(string='Usual issuing body', help="e.g. SGS, Control Union, Bureau Veritas.")
    reminder_days = fields.Integer(string='Remind before (days)', default=60)
    responsible_id = fields.Many2one('res.users', string='Responsible', ondelete='set null')
    plant_id = fields.Many2one('stock.warehouse', string='Plant', ondelete='set null')
    sequence_id = fields.Many2one('ir.sequence', string='Certificate numbering', readonly=True, copy=False,
                                  ondelete='set null', help="Numbers the certificates of this scheme, e.g. ORGANIC/2026/0001.")

    _code_uniq = models.Constraint('unique(code)', "The scheme code must be unique.")

    def _fp_next_certificate_name(self):
        """Next certificate number of this scheme: the scheme code, the year and a counter per scheme."""
        self.ensure_one()
        scheme = self.sudo()
        if not scheme.sequence_id:
            prefix = (scheme.code or scheme.name or 'CERT').upper().replace('_', '-').replace(' ', '-')
            scheme.sequence_id = self.env['ir.sequence'].sudo().create({
                'name': self.env._("Certificates %s", scheme.name), 'prefix': f"{prefix}/%(year)s/",
                'padding': 4, 'company_id': False, 'use_date_range': True,
            })
        return scheme.sequence_id.next_by_id()

    @api.constrains('validity_months', 'reminder_days')
    def _check_validity_months(self):
        for scheme in self:
            if scheme.validity_months < 0:
                raise ValidationError(self.env._("The usual validity cannot be negative."))
            if scheme.reminder_days < 0:
                raise ValidationError(self.env._("The reminder period cannot be negative."))


class FpClaimType(models.Model):
    """What a company may declare about a product (Organic, Sugar-free, Gluten-free, Vegan...) and the
    evidence the declaration needs."""

    _name = 'fp.claim.type'
    _inherit = ['fp.master']
    _description = 'Claim Type'
    _fp_audit_fields = ('name', 'code', 'active', 'requires_certification',
                        'scheme_ids', 'review_months', 'supplier_certificate_required')

    category = fields.Selection(
        [('certification', 'Certification claim'), ('nutrition', 'Nutrition claim'),
         ('dietary', 'Dietary or free-from claim'), ('other', 'Other')],
        default='other', required=True)
    legal_basis = fields.Char(string='Legal basis', help="Regulation or standard defining the claim.")
    mark_id = fields.Many2one(
        'fp.dietary.mark', string='Label mark', ondelete='set null',
        help="Dietary or certification mark of the product (Food tab) this claim backs. A claim of this type can be "
             "made only for a product that carries the mark. The mark is removed while the claim is suspended.")
    requires_certification = fields.Boolean(
        string='Needs a valid certification',
        help="The claim needs a valid certificate of one of the accepted schemes.")
    scheme_ids = fields.Many2many(
        'fp.certification.scheme', 'fp_claim_type_scheme_rel', 'claim_type_id', 'scheme_id',
        string='Accepted schemes')
    supplier_certificate_required = fields.Boolean(
        string='Supplier certificate in manufacturing', default=True,
        help="Manufacturing only: besides the company's own certificate, the claim needs a valid certificate of the "
             "same scheme held by the ingredient supplier. Distribution needs only one certificate.")
    review_months = fields.Integer(
        string='Review every (months)', default=12,
        help="An approved claim is reviewed again after this period. 0: no periodic review.")

    _code_uniq = models.Constraint('unique(code)', "The claim type code must be unique.")

    @api.constrains('requires_certification', 'scheme_ids')
    def _check_schemes(self):
        for claim_type in self:
            if claim_type.requires_certification and not claim_type.scheme_ids:
                raise ValidationError(self.env._(
                    "Claim type %s needs a certification: list the accepted schemes.", claim_type.name))

    @api.constrains('review_months')
    def _check_review_months(self):
        for claim_type in self:
            if claim_type.review_months < 0:
                raise ValidationError(self.env._("The review period cannot be negative."))
