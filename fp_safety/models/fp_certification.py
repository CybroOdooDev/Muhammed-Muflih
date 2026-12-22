# Part of Food Processing ERP Suite. See LICENSE file for full copyright and licensing details.
from dateutil.relativedelta import relativedelta

from odoo import api, fields, models

from odoo.exceptions import UserError, ValidationError

from .fp_product_claim import claim_system_write, claim_system_write_active, skip_claim_reassess


class FpComplianceItem(models.Model):
    """Certification details on the shared certificate of fp_base (fp.compliance.item).

    fp_base keeps the one expiry check, the reminders and the renewal chain; this module adds the
    scheme, the supporting documents and the link to the product claims. The product is chosen on the
    claim, so the certificate itself does not list products."""

    _inherit = 'fp.compliance.item'
    _fp_audit_fields = ('name', 'item_type', 'reference_number', 'issue_date', 'expiry_date', 'plant_id',
                        'responsible_id', 'fp_scheme_id', 'fp_holder', 'fp_partner_id')

    fp_scheme_id = fields.Many2one(
        'fp.certification.scheme', string='Scheme', ondelete='restrict', tracking=True, index='btree_not_null')
    fp_document_ids = fields.Many2many(
        'ir.attachment', 'fp_certificate_attachment_rel', 'certificate_id', 'attachment_id',
        string='Certificate document', help="Required on a certification: the certificate itself, plus the audit "
                                            "report, scope annex... if you have them.")
    fp_next_audit_date = fields.Date(string='Next audit', tracking=True)
    fp_holder = fields.Selection(
        [('own', 'Our company'), ('supplier', 'Supplier')], string='Held by', default='own', required=True,
        tracking=True, help="Our company: the certificate of our own operation. Supplier: the certificate of an "
                            "ingredient or product supplier.")
    fp_partner_id = fields.Many2one('res.partner', string='Supplier', ondelete='restrict', tracking=True,
                                    index='btree_not_null')
    # The Certifications menu offers only these two types; the Renewal Calendar keeps all of them.
    fp_record_type = fields.Selection(
        [('certificate', 'Certification'), ('audit', 'Audit')], string='Certification type',
        compute='_compute_fp_record_type', inverse='_inverse_fp_record_type')
    fp_claim_ids = fields.Many2many('fp.product.claim', 'fp_claim_certificate_rel', 'certificate_id', 'claim_id',
                                    string='Claims supported',
                                    help="Product claims this certificate supports, e.g. the Organic claims.")
    fp_supplier_claim_ids = fields.Many2many(
        'fp.product.claim', 'fp_claim_supplier_certificate_rel', 'certificate_id', 'claim_id',
        string='Claims supported as supplier certificate',
        help="Manufacturing: product claims for which this supplier certificate covers the ingredient.")
    fp_claim_count = fields.Integer(string='Claims', compute='_compute_fp_claim_count')
    fp_history_count = fields.Integer(string='History', compute='_compute_fp_history')

    @api.constrains('item_type', 'fp_document_ids')
    def _check_fp_certificate_document(self):
        for item in self:
            if item.item_type == 'certificate' and not item.fp_document_ids:
                raise ValidationError(self.env._(
                    "Attach the certificate document to %s: a certification cannot be saved without it.",
                    item.name))

    @api.constrains('fp_holder', 'fp_partner_id')
    def _check_fp_holder(self):
        for item in self:
            if item.fp_holder == 'supplier' and not item.fp_partner_id:
                raise ValidationError(self.env._("Select the supplier that holds %s.", item.name))

    @api.onchange('fp_holder')
    def _onchange_fp_holder(self):
        if self.fp_holder == 'own':
            self.fp_partner_id = False

    def _fp_all_claims(self):
        items = self.sudo()
        return items.fp_claim_ids | items.fp_supplier_claim_ids

    @api.depends('fp_claim_ids', 'fp_supplier_claim_ids')
    def _compute_fp_claim_count(self):
        for item in self:
            item.fp_claim_count = len(item._fp_all_claims())

    def _fp_history_chain(self):
        """Every certificate of the renewal chain of this one, oldest first."""
        self.ensure_one()
        first = self.sudo()
        while first.previous_id:
            first = first.previous_id
        chain = first
        current = first
        while current.renewed_by_id and current.renewed_by_id not in chain:
            current = current.renewed_by_id
            chain |= current
        return chain

    def _compute_fp_history(self):
        for item in self:
            item.fp_history_count = len(item._fp_history_chain()) if item.id else 0

    @api.depends('item_type')
    def _compute_fp_record_type(self):
        for item in self:
            item.fp_record_type = item.item_type if item.item_type in ('certificate', 'audit') else False

    def _inverse_fp_record_type(self):
        for item in self.filtered('fp_record_type'):
            if item.item_type != item.fp_record_type:
                item.item_type = item.fp_record_type

    @api.onchange('fp_record_type')
    def _onchange_fp_record_type(self):
        if self.fp_record_type:
            self.item_type = self.fp_record_type
            if self.fp_record_type == 'audit':
                self.fp_scheme_id = False

    @api.onchange('fp_scheme_id')
    def _onchange_fp_scheme_id(self):
        scheme = self.fp_scheme_id
        if not scheme:
            return
        self.item_type = 'certificate'
        if not self.id:
            self.name = self.env._("New")      # numbered by the scheme on save
        if not self.issue_date:
            self.issue_date = fields.Date.context_today(self)
        if scheme.validity_months:
            self.expiry_date = self.issue_date + relativedelta(months=scheme.validity_months)
        if scheme.authority or scheme.owner:
            self.authority = scheme.authority or scheme.owner
        if scheme.reminder_days:
            self.reminder_days = scheme.reminder_days
        if scheme.responsible_id:
            self.responsible_id = scheme.responsible_id
        if scheme.plant_id:
            self.plant_id = scheme.plant_id

    @api.depends('name', 'fp_holder', 'fp_partner_id')
    def _compute_display_name(self):
        super()._compute_display_name()
        for item in self.filtered(lambda i: i.fp_holder == 'supplier' and i.fp_partner_id):
            item.display_name = f"{item.display_name} ({item.fp_partner_id.name})"

    def _fp_expiry_state_on(self, today):
        # A new certificate in the form has no expiry date yet: fp_base would compare False with a date.
        if not self.expiry_date or not self.reminder_date:
            return 'closed' if self.state != 'active' else 'valid'
        return super()._fp_expiry_state_on(today)

    # ------------------------------------------------------------------
    # Renewal and claim reassessment
    # ------------------------------------------------------------------
    def action_renew(self):
        action = super().action_renew()
        action['context'].update({
            'default_fp_scheme_id': self.fp_scheme_id.id,
            'default_reference_number': self.reference_number,
            'default_fp_holder': self.fp_holder,
            'default_fp_partner_id': self.fp_partner_id.id,
        })
        return action

    @api.model_create_multi
    def create(self, vals_list):
        # fp_base closes the renewed certificate inside create: move the claim links first, then reassess,
        # so the claims never see a gap between the old and the new certificate.
        # A certificate of a scheme is numbered by the scheme, e.g. ORGANIC/2026/0001 (also on a renewal or copy).
        schemes = self.env['fp.certification.scheme']
        for vals in vals_list:
            if vals.get('fp_scheme_id'):
                vals['name'] = schemes.browse(vals['fp_scheme_id'])._fp_next_certificate_name()
        with skip_claim_reassess():
            items = super().create(vals_list)
            renewed = self.browse()
            for item in items.filtered('previous_id'):
                renewed |= item.previous_id
                item._fp_take_over_claims(item.previous_id)
        (items | renewed)._fp_all_claims()._fp_reassess()
        return items

    def _fp_take_over_claims(self, previous):
        """A renewal takes over the claims the renewed certificate supported."""
        self.ensure_one()
        own_claims = previous.sudo().fp_claim_ids
        supplier_claims = previous.sudo().fp_supplier_claim_ids
        claims = own_claims | supplier_claims
        if not claims:
            return
        with claim_system_write():
            own_claims.write({'certificate_ids': [(3, previous.id), (4, self.id)]})
            supplier_claims.write({'supplier_certificate_ids': [(3, previous.id), (4, self.id)]})
        for claim in claims:
            claim.message_post(body=self.env._(
                "Certificate %(old)s was renewed by %(new)s; the claim now relies on the renewal.",
                old=previous.display_name, new=self.display_name))

    def write(self, vals):
        reassess = {'state', 'expiry_date', 'fp_scheme_id', 'active', 'fp_holder', 'fp_partner_id'} & set(vals)
        if {'fp_claim_ids', 'fp_supplier_claim_ids'} & set(vals) and not claim_system_write_active():
            before = {item.id: item._fp_all_claims() for item in self}
            result = super().write(vals)
            changed = self.env['fp.product.claim']
            for item in self:
                after = item._fp_all_claims()
                changed |= (before[item.id] - after) | (after - before[item.id])
            if changed.filtered(lambda c: c.state not in ('draft', 'suspended')):
                raise UserError(self.env._(
                    "Only a draft or suspended claim can be linked to or removed from a certificate. "
                    "Revise the claim first."))
            if reassess:
                self._fp_all_claims()._fp_reassess()
            return result
        result = super().write(vals)
        if reassess:
            self._fp_all_claims()._fp_reassess()
        return result

    def action_fp_view_claims(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'name': self.env._("Claims relying on %s", self.name),
            'res_model': 'fp.product.claim', 'view_mode': 'list,form',
            'domain': [('id', 'in', self._fp_all_claims().ids)],
        }

    def action_fp_view_history(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'name': self.env._("Certification history"),
            'res_model': self._name, 'view_mode': 'list,form',
            'domain': [('id', 'in', self._fp_history_chain().ids)],
            'context': {'active_test': False},
        }
