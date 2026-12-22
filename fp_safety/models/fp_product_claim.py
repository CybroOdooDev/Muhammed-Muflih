# Part of Food Processing ERP Suite. See LICENSE file for full copyright and licensing details.
import contextlib
from contextvars import ContextVar
from datetime import timedelta

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

# Set only by the code of this module (never by an RPC context): lets the workflow write the fields
# users cannot write, and lets the system skip a reassessment while a renewal moves the certificate links.
_SYSTEM_WRITE = ContextVar('fp_claim_system_write', default=False)
_SKIP_REASSESS = ContextVar('fp_claim_skip_reassess', default=False)


@contextlib.contextmanager
def claim_system_write():
    token = _SYSTEM_WRITE.set(True)
    try:
        yield
    finally:
        _SYSTEM_WRITE.reset(token)


def claim_system_write_active():
    return _SYSTEM_WRITE.get()


@contextlib.contextmanager
def skip_claim_reassess():
    token = _SKIP_REASSESS.set(True)
    try:
        yield
    finally:
        _SKIP_REASSESS.reset(token)


CLAIM_STATES = [
    ('draft', 'Draft'),
    ('submitted', 'Under review'),
    ('approved', 'Approved'),
    ('suspended', 'Suspended'),
    ('withdrawn', 'Withdrawn'),
]
SUPPORT_STATES = [('supported', 'Supported'), ('at_risk', 'Evidence expiring'), ('unsupported', 'Not supported')]
# Written only by the workflow buttons.
WORKFLOW_FIELDS = {'state', 'submitted_by_id', 'submitted_date', 'approved_by_id', 'approved_date',
                   'next_review_date', 'suspension_reason'}
# What the claim says: changed only on a draft, so an approval always covers what is declared.
CLAIM_CONTENT_FIELDS = {'claim_type_id', 'product_tmpl_id', 'claim_text', 'company_id'}
# Certificates and documents can be changed while the claim is drafted or suspended (to restore its support).
EVIDENCE_FIELDS = {'certificate_ids', 'supplier_certificate_ids', 'document_ids', 'document_valid_until'}
EVIDENCE_EDIT_STATES = ('draft', 'suspended')
EXPIRING_DAYS = 30


class FpProductClaim(models.Model):
    """A statement a company makes about one of its products (Organic, Sugar-free, Gluten-free, Vegan...).

    It is drafted with its evidence, submitted, reviewed and approved by QA or Food Safety. Only an approved
    claim whose evidence is still valid can be declared on a label. When a certificate expires or a laboratory
    result no longer meets a threshold, the approved claim is suspended automatically."""

    _name = 'fp.product.claim'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'fp.audit.mixin']
    _description = 'Product Claim'
    _order = 'id desc'
    _check_company_auto = True
    _fp_audit_fields = ('claim_type_id', 'product_tmpl_id', 'claim_text', 'user_id')
    _fp_audit_state_field = 'state'

    name = fields.Char(string='Reference', default='New', readonly=True, copy=False)
    claim_type_id = fields.Many2one(
        'fp.claim.type', string='Type', required=True, ondelete='restrict', tracking=True, index=True,
        domain="[('mark_id', 'in', product_mark_ids)]",
        help="Offered from the dietary and certification marks on the product's Food tab.")
    category = fields.Selection(related='claim_type_id.category')
    mark_id = fields.Many2one(related='claim_type_id.mark_id', string='Label mark')
    product_tmpl_id = fields.Many2one(
        'product.template', string='Product', required=True, ondelete='restrict', tracking=True, index=True,
        domain="[('fp_is_food', '=', True)]", check_company=True)
    product_mark_ids = fields.Many2many(related='product_tmpl_id.fp_dietary_mark_ids', string='Product marks')
    requires_certification = fields.Boolean(related='claim_type_id.requires_certification')
    claim_text = fields.Char(string='Label wording', tracking=True,
                             help="Wording as it appears on the label, e.g. 'Certified organic'.")
    user_id = fields.Many2one('res.users', string='Responsible', default=lambda self: self.env.user, tracking=True)
    state = fields.Selection(CLAIM_STATES, default='draft', required=True, readonly=True, copy=False,
                             tracking=True, index=True)
    business_type = fields.Selection(related='company_id.fp_business_type', string='Business type')
    certificate_ids = fields.Many2many(
        'fp.compliance.item', 'fp_claim_certificate_rel', 'claim_id', 'certificate_id', string='Certificates',
        domain="[('item_type', '=', 'certificate'), ('state', '=', 'active'), ('fp_scheme_id', 'in', accepted_scheme_ids), "
               "('fp_holder', 'in', ['own'] if business_type == 'manufacturing' else ['own', 'supplier'])]",
        check_company=True,
        help="Manufacturing: the company's own certificate of an accepted scheme. Distribution: any certificate of an "
             "accepted scheme, usually the producer's. One valid certificate is enough. Also shown on the "
             "certificate's Claims supported tab.")
    supplier_certificate_ids = fields.Many2many(
        'fp.compliance.item', 'fp_claim_supplier_certificate_rel', 'claim_id', 'certificate_id',
        string='Supplier certificates',
        domain="[('item_type', '=', 'certificate'), ('state', '=', 'active'), ('fp_scheme_id', 'in', accepted_scheme_ids), "
               "('fp_holder', '=', 'supplier')]",
        check_company=True,
        help="Manufacturing: the certificate of the ingredient supplier, of an accepted scheme. One valid supplier "
             "certificate is enough.")
    supplier_certificate_required = fields.Boolean(compute='_compute_supplier_certificate_required')
    accepted_scheme_ids = fields.Many2many(related='claim_type_id.scheme_ids', string='Accepted schemes')
    document_ids = fields.Many2many(
        'ir.attachment', 'fp_claim_attachment_rel', 'claim_id', 'attachment_id', string='Supporting document',
        help="Required: supplier declaration, lab report or other file that supports the claim.")
    document_valid_until = fields.Date(
        string='Documents valid until', help="Leave empty when the documents do not expire.")
    review_ids = fields.One2many('fp.claim.review', 'claim_id', string='Approval history', readonly=True)
    submitted_by_id = fields.Many2one('res.users', string='Submitted by', readonly=True, copy=False)
    submitted_date = fields.Datetime(string='Submitted on', readonly=True, copy=False)
    approved_by_id = fields.Many2one('res.users', string='Approved by', readonly=True, copy=False)
    approved_date = fields.Datetime(string='Approved on', readonly=True, copy=False)
    next_review_date = fields.Date(string='Next review', readonly=True, copy=False, index=True)
    suspension_reason = fields.Text(readonly=True, copy=False)
    support_state = fields.Selection(SUPPORT_STATES, string='Support', compute='_compute_support',
                                     search='_search_support_state')
    support_issues = fields.Text(string='Support check', compute='_compute_support')
    can_approve = fields.Boolean(compute='_compute_can_approve')
    note = fields.Html()
    company_id = fields.Many2one('res.company', required=True, index=True, default=lambda self: self.env.company)

    @api.constrains('product_tmpl_id', 'claim_type_id', 'state')
    def _check_one_open_claim(self):
        for claim in self.filtered(lambda c: c.state != 'withdrawn'):
            other = self.search_count([
                ('id', '!=', claim.id), ('product_tmpl_id', '=', claim.product_tmpl_id.id),
                ('claim_type_id', '=', claim.claim_type_id.id), ('state', '!=', 'withdrawn'),
                ('company_id', '=', claim.company_id.id),
            ])
            if other:
                raise UserError(self.env._(
                    "%(product)s already has a %(claim)s claim. Revise it, or withdraw it before creating a new one.",
                    product=claim.product_tmpl_id.display_name, claim=claim.claim_type_id.name))

    # ------------------------------------------------------------------
    # Support check
    # ------------------------------------------------------------------
    @api.depends('claim_type_id', 'company_id.fp_business_type')
    def _compute_supplier_certificate_required(self):
        for claim in self:
            claim_type = claim.sudo().claim_type_id
            claim.supplier_certificate_required = bool(
                claim.company_id.fp_business_type == 'manufacturing' and claim_type.requires_certification
                and claim_type.supplier_certificate_required)

    def _fp_certificate_status(self, cert, holder=None):
        """(status, message) of one linked certificate: valid, expiring or invalid, and why.
        ``holder`` ('own' or 'supplier'): who must hold the certificate, if it matters."""
        cert = cert.sudo()
        today = fields.Date.context_today(self)
        if holder == 'own' and cert.fp_holder != 'own':
            return 'invalid', self.env._(
                "Certificate %s belongs to a supplier: in manufacturing, select it under Supplier certificates and "
                "select the company's own certificate under Certificates.", cert.display_name)
        if holder == 'supplier' and cert.fp_holder != 'supplier':
            return 'invalid', self.env._(
                "Certificate %s is the company's own: select it under Certificates.", cert.display_name)
        if cert.state != 'active' or not cert.active:
            return 'invalid', self.env._("Certificate %s is no longer active: link the renewed one.", cert.display_name)
        if cert.expiry_date and cert.expiry_date < today:
            return 'invalid', self.env._("Certificate %(cert)s expired on %(date)s: renew it.",
                                         cert=cert.display_name, date=cert.expiry_date)
        schemes = self.sudo().claim_type_id.scheme_ids
        if schemes and cert.fp_scheme_id not in schemes:
            return 'invalid', self.env._("Certificate %(cert)s is not of an accepted scheme (%(schemes)s).",
                                         cert=cert.display_name, schemes=', '.join(schemes.mapped('name')))
        if cert.reminder_date and cert.reminder_date <= today:
            return 'expiring', self.env._("Certificate %(cert)s expires on %(date)s: plan the renewal.",
                                          cert=cert.display_name, date=cert.expiry_date)
        return 'valid', False

    def _fp_support_problems(self):
        """(blocking problems, warnings) of the claim, as lists of messages."""
        self.ensure_one()
        claim = self.sudo()
        claim_type = claim.claim_type_id
        today = fields.Date.context_today(self)
        blocking, warnings = [], []
        schemes = ', '.join(claim_type.scheme_ids.mapped('name'))
        manufacturing = claim.company_id.fp_business_type == 'manufacturing'
        # Certificates: one valid certificate per field is enough; the others only warn.
        own_missing = self.env._(
            "A valid certificate of %(schemes)s held by the company is required: select it in Certificates on the "
            "claim (create it first under Compliance and Audits › Certifications if there is none).", schemes=schemes) \
            if manufacturing else self.env._(
            "A valid certificate of %(schemes)s is required: select it in Certificates on the claim "
            "(create it first under Compliance and Audits › Certifications if there is none).", schemes=schemes)
        claim._fp_check_certificates(
            claim.certificate_ids, 'own' if manufacturing else None, claim_type.requires_certification,
            own_missing, blocking, warnings)
        if manufacturing or claim.supplier_certificate_ids:
            claim._fp_check_certificates(
                claim.supplier_certificate_ids, 'supplier', claim.supplier_certificate_required,
                self.env._("A valid %(schemes)s certificate of the ingredient supplier is required: select it in "
                           "Supplier certificates (Held by: Supplier).", schemes=schemes),
                blocking, warnings)
        # Documents
        until = claim.document_valid_until
        if claim.document_ids and until and until < today:
            blocking.append(self.env._("The documents expired on %s: attach current ones.", until))
        elif claim.document_ids and until and until <= today + timedelta(days=EXPIRING_DAYS):
            warnings.append(self.env._("The documents expire on %s.", until))
        elif not claim.document_ids:
            blocking.append(self.env._("Attach the supporting document (e.g. a supplier declaration)."))
        return blocking, warnings

    def _fp_check_certificates(self, certs, holder, required, missing_message, blocking, warnings):
        """Add the problems of one certificate field: one valid certificate is enough, the invalid ones then
        only warn; with none valid they block, and a required field with no certificate blocks."""
        self.ensure_one()
        valid, invalid = certs.browse(), []
        for cert in certs:
            status, message = self._fp_certificate_status(cert, holder)
            if status == 'invalid':
                invalid.append(message)
            else:
                valid |= cert
                if status == 'expiring':
                    warnings.append(message)
        if valid:
            warnings += invalid
        else:
            blocking += invalid
            if required and not invalid:
                blocking.append(missing_message)

    @api.depends('certificate_ids', 'certificate_ids.state', 'certificate_ids.active', 'certificate_ids.expiry_date',
                 'certificate_ids.fp_scheme_id', 'certificate_ids.fp_holder',
                 'supplier_certificate_ids', 'supplier_certificate_ids.state', 'supplier_certificate_ids.active',
                 'supplier_certificate_ids.expiry_date', 'supplier_certificate_ids.fp_scheme_id',
                 'supplier_certificate_ids.fp_holder', 'company_id.fp_business_type',
                 'document_ids', 'document_valid_until', 'claim_type_id', 'product_tmpl_id')
    @api.depends_context('uid')
    def _compute_support(self):
        for claim in self:
            if not claim.claim_type_id or not claim.product_tmpl_id:
                claim.support_state = 'unsupported'
                claim.support_issues = False
                continue
            blocking, warnings = claim._fp_support_problems()
            claim.support_state = 'unsupported' if blocking else 'at_risk' if warnings else 'supported'
            claim.support_issues = '\n'.join(f"• {message}" for message in blocking + warnings) or False

    def _search_support_state(self, operator, value):
        if operator not in ('=', '!=', 'in', 'not in'):
            raise UserError(self.env._("Unsupported search on Support."))
        wanted = {value} if isinstance(value, str) else set(value or [])
        claims = self.sudo().search([('state', '!=', 'withdrawn')])
        matching = claims.filtered(lambda claim: claim.support_state in wanted)
        return [('id', 'not in' if operator in ('!=', 'not in') else 'in', matching.ids)]

    @api.depends_context('uid')
    def _compute_can_approve(self):
        allowed = self._fp_is_approver()
        for claim in self:
            claim.can_approve = allowed and claim.submitted_by_id != self.env.user

    # ------------------------------------------------------------------
    # ORM
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        if not _SYSTEM_WRITE.get():
            for vals in vals_list:
                forced = {key for key in WORKFLOW_FIELDS & set(vals) if vals[key] and vals[key] != 'draft'}
                if forced:
                    raise UserError(self.env._("A claim starts as a draft. Use the workflow buttons."))
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('fp.product.claim') or 'New'
        claims = super().create(vals_list)
        claims._fp_check_product_mark()
        return claims

    def _fp_check_product_mark(self):
        """A claim backs one of the dietary or certification marks on the product's Food tab."""
        if _SYSTEM_WRITE.get():
            return
        for claim in self.sudo():
            mark = claim.claim_type_id.mark_id
            if mark and mark not in claim.product_tmpl_id.fp_dietary_mark_ids:
                raise UserError(self.env._(
                    "%(product)s does not carry the %(mark)s mark. Add it on the product's Food tab "
                    "(Dietary and certification marks) before making the claim.",
                    product=claim.product_tmpl_id.display_name, mark=mark.name))

    def write(self, vals):
        if not _SYSTEM_WRITE.get():
            if WORKFLOW_FIELDS & set(vals):
                raise UserError(self.env._("The status of a claim changes only through its workflow buttons."))
            if CLAIM_CONTENT_FIELDS & set(vals) and self.filtered(lambda c: c.state != 'draft'):
                raise UserError(self.env._(
                    "The claim, the product and the wording can be changed only on a draft. Revise the claim first."))
            if EVIDENCE_FIELDS & set(vals) and self.filtered(lambda c: c.state not in EVIDENCE_EDIT_STATES):
                raise UserError(self.env._(
                    "The certificates and documents of a claim under review or approved cannot be changed. "
                    "Revise the claim first."))
        result = super().write(vals)
        if {'claim_type_id', 'product_tmpl_id'} & set(vals):
            self._fp_check_product_mark()
        return result

    def unlink(self):
        if self.filtered(lambda c: c.state != 'draft' or c.review_ids):
            raise UserError(self.env._(
                "Only a draft claim that was never submitted can be deleted. Withdraw the claim instead."))
        return super().unlink()

    # ------------------------------------------------------------------
    # Workflow
    # ------------------------------------------------------------------
    @api.model
    def _fp_is_approver(self):
        user = self.env.user
        return user.has_group('fp_base.group_fp_qa_manager') or user.has_group('fp_safety.group_fp_food_safety')

    def _fp_check_approver(self):
        if not self._fp_is_approver():
            raise AccessError(self.env._("Only a QA Manager or a Food Safety Admin can decide on a claim."))

    def _fp_log(self, action, reason=False):
        rows = []
        for claim in self:
            rows.append({
                'claim_id': claim.id, 'action': action, 'user_id': self.env.user.id,
                'reason': reason or False, 'support_note': claim.support_issues or False,
            })
        self.env['fp.claim.review'].sudo().create(rows)

    def _fp_set(self, vals, reason=None):
        with claim_system_write():
            self.with_context(fp_reason=reason or False).write(vals)

    def _fp_raise_blocking(self):
        for claim in self:
            blocking, _warnings = claim._fp_support_problems()
            if blocking:
                raise UserError(self.env._(
                    "%(claim)s cannot go further yet:\n%(problems)s",
                    claim=claim.display_name, problems='\n'.join(f"• {message}" for message in blocking)))

    def action_submit(self):
        for claim in self:
            if claim.state not in ('draft', 'suspended'):
                raise UserError(self.env._("Only a draft or suspended claim can be submitted."))
        self._fp_raise_blocking()
        self._fp_set({'state': 'submitted', 'submitted_by_id': self.env.user.id,
                      'submitted_date': fields.Datetime.now(), 'suspension_reason': False})
        self._fp_log('submit')
        for claim in self:
            self.env['fp.alert'].notify('claim_submitted', claim, body=self.env._(
                "Claim %(claim)s on %(product)s is waiting for review.",
                claim=claim.display_name, product=claim.product_tmpl_id.display_name))
        return True

    def action_approve(self):
        self._fp_check_approver()
        for claim in self:
            if claim.state != 'submitted':
                raise UserError(self.env._("Only a claim under review can be approved."))
            if claim.submitted_by_id == self.env.user:
                raise UserError(self.env._(
                    "You submitted %s. Another QA Manager or Food Safety Admin must approve it.", claim.display_name))
        self._fp_raise_blocking()
        now = fields.Datetime.now()
        today = fields.Date.context_today(self)
        for claim in self:
            months = claim.claim_type_id.review_months
            claim._fp_set({
                'state': 'approved', 'approved_by_id': self.env.user.id, 'approved_date': now,
                'next_review_date': today + relativedelta(months=months) if months else False,
            })
            claim.activity_unlink(['mail.mail_activity_data_todo'])
        self._fp_log('approve')
        self._fp_add_marks()
        return True

    def action_reject(self, reason):
        self._fp_check_approver()
        if self.filtered(lambda c: c.state != 'submitted'):
            raise UserError(self.env._("Only a claim under review can be rejected."))
        self._fp_set({'state': 'draft'}, reason)
        self._fp_log('reject', reason)
        for claim in self:
            claim.activity_unlink(['mail.mail_activity_data_todo'])
            if claim.user_id:
                claim.activity_schedule('mail.mail_activity_data_todo', user_id=claim.user_id.id,
                                        summary=self.env._("Claim rejected"), note=reason)
        return True

    def action_suspend(self, reason):
        """Manual suspension by QA or Food Safety."""
        self._fp_check_approver()
        if self.filtered(lambda c: c.state != 'approved'):
            raise UserError(self.env._("Only an approved claim can be suspended."))
        self._fp_suspend(reason)
        return True

    def _fp_suspend(self, reason, automatic=False):
        self._fp_set({'state': 'suspended', 'suspension_reason': reason}, reason)
        self._fp_log('auto_suspend' if automatic else 'suspend', reason)
        self._fp_remove_marks()
        for claim in self:
            body = self.env._("Claim %(claim)s on %(product)s is suspended and can no longer be declared:\n%(reason)s",
                              claim=claim.display_name, product=claim.product_tmpl_id.display_name, reason=reason)
            self.env['fp.alert'].notify('claim_suspended', claim, body=body)
            if claim.user_id:
                claim.sudo().activity_schedule('mail.mail_activity_data_todo', user_id=claim.user_id.id,
                                               summary=self.env._("Restore or withdraw suspended claim"), note=body)

    def action_withdraw(self, reason):
        self._fp_check_approver()
        if self.filtered(lambda c: c.state == 'withdrawn'):
            raise UserError(self.env._("The claim is already withdrawn."))
        was_approved = self.filtered(lambda c: c.state == 'approved')
        self._fp_set({'state': 'withdrawn'}, reason)
        self._fp_log('withdraw', reason)
        was_approved._fp_remove_marks()
        self.activity_unlink(['mail.mail_activity_data_todo'])
        return True

    def action_revise(self, reason):
        """Back to draft to change the claim. An approved claim stops being declarable until it is approved again."""
        if self.filtered(lambda c: c.state not in ('approved', 'suspended')):
            raise UserError(self.env._("Only an approved or suspended claim can be revised."))
        was_approved = self.filtered(lambda c: c.state == 'approved')
        self._fp_set({'state': 'draft'}, reason)
        self._fp_log('revise', reason)
        was_approved._fp_remove_marks()
        return True

    def action_confirm_review(self):
        """Periodic review: QA confirms the claim still holds and the next review is planned."""
        self._fp_check_approver()
        if self.filtered(lambda c: c.state != 'approved'):
            raise UserError(self.env._("Only an approved claim can be reviewed."))
        self._fp_raise_blocking()
        today = fields.Date.context_today(self)
        for claim in self:
            months = claim.claim_type_id.review_months
            claim._fp_set({'next_review_date': today + relativedelta(months=months) if months else False})
        self._fp_log('review')
        self.activity_unlink(['mail.mail_activity_data_todo'])
        return True

    def _fp_open_reason(self, action):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'res_model': 'fp.claim.reason.wizard', 'view_mode': 'form',
            'target': 'new', 'name': dict(self.env['fp.claim.reason.wizard']._fields['action'].selection)[action],
            'context': {'default_action': action, 'default_claim_id': self.id},
        }

    def action_open_reject(self):
        return self._fp_open_reason('reject')

    def action_open_suspend(self):
        return self._fp_open_reason('suspend')

    def action_open_withdraw(self):
        return self._fp_open_reason('withdraw')

    def action_open_revise(self):
        return self._fp_open_reason('revise')

    # ------------------------------------------------------------------
    # Label marks and declaration
    # ------------------------------------------------------------------
    def _fp_add_marks(self):
        for claim in self.filtered('mark_id'):
            product = claim.product_tmpl_id.sudo()
            if claim.mark_id not in product.fp_dietary_mark_ids:
                product.with_context(fp_reason=self.env._("Claim %s approved.", claim.name)).write(
                    {'fp_dietary_mark_ids': [(4, claim.mark_id.id)]})

    def _fp_remove_marks(self):
        for claim in self.filtered('mark_id'):
            product = claim.product_tmpl_id.sudo()
            still_supported = self.sudo().search_count([
                ('id', '!=', claim.id), ('product_tmpl_id', '=', product.id),
                ('claim_type_id.mark_id', '=', claim.mark_id.id), ('state', '=', 'approved'),
            ])
            if not still_supported and claim.mark_id in product.fp_dietary_mark_ids:
                product.with_context(fp_reason=self.env._("Claim %s no longer approved.", claim.name)).write(
                    {'fp_dietary_mark_ids': [(3, claim.mark_id.id)]})

    @api.model
    def _fp_label_claims(self, product_tmpl):
        """Claims that may be declared on the label of a product: approved and still supported."""
        claims = self.sudo().search([('product_tmpl_id', '=', product_tmpl.id), ('state', '=', 'approved')])
        return claims.filtered(lambda claim: claim.support_state != 'unsupported')

    # ------------------------------------------------------------------
    # Reassessment
    # ------------------------------------------------------------------
    def _fp_reassess(self):
        """Suspend the approved claims whose evidence no longer supports them."""
        if _SKIP_REASSESS.get():
            return self.browse()
        suspended = self.browse()
        for claim in self.sudo().filtered(lambda c: c.state == 'approved'):
            blocking, _warnings = claim._fp_support_problems()
            if blocking:
                claim._fp_suspend('\n'.join(blocking), automatic=True)
                suspended |= claim
        return suspended

    @api.model
    def _fp_reassess_products(self, product_tmpls):
        if not product_tmpls or _SKIP_REASSESS.get():
            return self.browse()
        claims = self.sudo().search([('product_tmpl_id', 'in', product_tmpls.ids), ('state', '=', 'approved')])
        return claims._fp_reassess()

    @api.model
    def _cron_fp_reassess_claims(self):
        """Daily: suspend approved claims that lost their support (expired certificate, failed result...)
        and remind QA of the claims due for their periodic review."""
        claims = self.sudo().search([('state', '=', 'approved')])
        claims._fp_reassess()
        today = fields.Date.context_today(self)
        due = self.sudo().search([('state', '=', 'approved'), ('next_review_date', '!=', False),
                                  ('next_review_date', '<=', today)])
        for claim in due:
            overdue = (today - claim.next_review_date).days
            if overdue % 7 == 0:
                self.env['fp.alert'].notify('claim_review_due', claim, body=self.env._(
                    "Claim %(claim)s on %(product)s is due for its periodic review (%(date)s).",
                    claim=claim.display_name, product=claim.product_tmpl_id.display_name,
                    date=claim.next_review_date))

    @api.depends('name', 'claim_type_id', 'product_tmpl_id')
    def _compute_display_name(self):
        for claim in self:
            if claim.claim_type_id and claim.product_tmpl_id:
                claim.display_name = f"{claim.name} {claim.claim_type_id.name} – {claim.product_tmpl_id.name}"
            else:
                claim.display_name = claim.name


class FpClaimReview(models.Model):
    """Append-only approval history of a claim."""

    _name = 'fp.claim.review'
    _description = 'Claim Approval History'
    _order = 'date desc, id desc'

    claim_id = fields.Many2one('fp.product.claim', required=True, ondelete='cascade', index=True, readonly=True)
    company_id = fields.Many2one(related='claim_id.company_id', store=True, index=True)
    action = fields.Selection(
        [('submit', 'Submitted'), ('approve', 'Approved'), ('reject', 'Rejected'), ('suspend', 'Suspended'),
         ('auto_suspend', 'Suspended automatically'), ('withdraw', 'Withdrawn'), ('revise', 'Sent back to draft'),
         ('review', 'Periodic review confirmed')], required=True, readonly=True)
    user_id = fields.Many2one('res.users', string='By', required=True, readonly=True)
    date = fields.Datetime(default=fields.Datetime.now, required=True, readonly=True)
    reason = fields.Text(readonly=True)
    support_note = fields.Text(string='Support at that time', readonly=True)

    def write(self, vals):
        raise UserError(self.env._("The approval history cannot be changed."))

    def unlink(self):
        if not self.env.su:
            raise UserError(self.env._("The approval history cannot be deleted."))
        return super().unlink()
