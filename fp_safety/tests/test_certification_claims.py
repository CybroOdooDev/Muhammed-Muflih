# Part of Food Processing ERP Suite. See LICENSE file for full copyright and licensing details.
from datetime import timedelta

from freezegun import freeze_time

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import Form, tagged

from .common import FpSafetyCommon


@tagged('post_install', '-at_install')
class TestCertificationClaims(FpSafetyCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.today = fields.Date.today()
        cls.juice = cls.env['product.template'].create({'name': 'Mango juice', 'fp_is_food': True})
        cls.drink = cls.env['product.template'].create({'name': 'Mango drink zero', 'fp_is_food': True})
        cls.organic = cls.env.ref('fp_safety.claim_type_organic')
        cls.sugar_free = cls.env.ref('fp_safety.claim_type_sugar_free')
        cls.vegan = cls.env.ref('fp_safety.claim_type_vegan')
        cls.mark_organic = cls.env.ref('fp_base.mark_organic')
        # the tests below the manufacturing section run as a distributor: one certificate is enough
        cls.env.company.fp_business_type = 'distribution'
        cls.supplier = cls.env['res.partner'].create({'name': 'Mango Pulp Supplier'})
        cls.cert = cls.env['fp.compliance.item'].with_user(cls.safety_user).create({
            'name': 'Organic certificate', 'item_type': 'certificate', 'fp_document_ids': cls._cert_doc_cmd(),
            'fp_scheme_id': cls.env.ref('fp_safety.scheme_organic').id,
            'issue_date': cls.today - timedelta(days=30), 'expiry_date': cls.today + timedelta(days=200),
            'reminder_days': 30,
        })

    @classmethod
    def _cert_doc(cls):
        return cls.env['ir.attachment'].with_user(cls.safety_user).create(
            {'name': 'certificate.pdf', 'raw': b'%PDF-1.4 certificate'})

    @classmethod
    def _cert_doc_cmd(cls):
        return [(6, 0, cls._cert_doc().ids)]

    def _doc(self, user=None):
        return self.env['ir.attachment'].with_user(user or self.qc_user).create(
            {'name': 'declaration.pdf', 'raw': b'%PDF-1.4 doc'})

    def _claim(self, claim_type=None, product=None, cert=None, user=None, doc=True):
        # the product carries the mark on its Food tab before the claim is made
        (product or self.juice).fp_dietary_mark_ids = [(4, (claim_type or self.organic).mark_id.id)]
        vals = {'claim_type_id': (claim_type or self.organic).id, 'product_tmpl_id': (product or self.juice).id,
                'claim_text': 'Certified organic'}
        if doc:
            vals['document_ids'] = [(6, 0, self._doc(user).ids)]
        if cert is not False and (claim_type or self.organic) == self.organic:
            vals['certificate_ids'] = [(6, 0, (cert or self.cert).ids)]
        return self.env['fp.product.claim'].with_user(user or self.qc_user).create(vals)

    def _approved(self, **kwargs):
        claim = self._claim(**kwargs)
        claim.action_submit()
        claim.with_user(self.safety_user).action_approve()
        return claim

    # ------------------------------------------------------------------
    # Certification management
    # ------------------------------------------------------------------
    def test_scheme_proposes_type_name_and_expiry(self):
        form = Form(self.env['fp.compliance.item'].with_user(self.safety_user))
        form.issue_date = self.today
        form.fp_scheme_id = self.env.ref('fp_safety.scheme_fssc22000')
        self.assertEqual(form.item_type, 'certificate')
        self.assertEqual(form.name, 'New')
        self.assertEqual(form.expiry_date, self.today.replace(year=self.today.year + 3))
        form.fp_document_ids.add(self._cert_doc())
        cert = form.save()
        self.assertEqual(cert.expiry_state, 'valid')
        year = fields.Date.today().year
        self.assertRegex(cert.name, rf'^FSSC22000/{year}/\d{{4}}$')
        second = cert.copy()
        self.assertEqual(int(second.name[-4:]), int(cert.name[-4:]) + 1, "one counter per scheme")
        self.assertRegex(self.cert.name, rf'^ORGANIC/{year}/\d{{4}}$')
        non_gmo = self.env['fp.compliance.item'].create({
            'name': 'x', 'item_type': 'certificate', 'expiry_date': self.today + timedelta(days=90),
            'fp_document_ids': self._cert_doc_cmd(),
            'fp_scheme_id': self.env.ref('fp_safety.scheme_non_gmo').id})
        self.assertTrue(non_gmo.name.startswith('NON-GMO/'))
        licence = self.env['fp.compliance.item'].create({
            'name': 'FSSAI licence', 'item_type': 'licence', 'expiry_date': self.today + timedelta(days=90)})
        self.assertEqual(licence.name, 'FSSAI licence', "items without a scheme keep their title")

    # ------------------------------------------------------------------
    # Manufacturing: own certificate + ingredient supplier certificate
    # ------------------------------------------------------------------
    def _supplier_cert(self, **extra):
        values = {'name': 'Supplier organic certificate', 'item_type': 'certificate',
                  'fp_scheme_id': self.env.ref('fp_safety.scheme_organic').id, 'fp_holder': 'supplier',
                  'fp_partner_id': self.supplier.id, 'fp_document_ids': self._cert_doc_cmd(),
                  'issue_date': self.today - timedelta(days=30), 'expiry_date': self.today + timedelta(days=200),
                  'reminder_days': 30}
        values.update(extra)
        return self.env['fp.compliance.item'].with_user(self.safety_user).create(values)

    def test_manufacturing_needs_own_and_supplier_certificate(self):
        self.env.company.fp_business_type = 'manufacturing'
        supplier_cert = self._supplier_cert()
        self.assertIn('Mango Pulp Supplier', supplier_cert.display_name)
        claim = self._claim()
        self.assertTrue(claim.supplier_certificate_required)
        self.assertEqual(claim.support_state, 'unsupported')
        self.assertIn('certificate of the ingredient supplier', claim.support_issues)
        with self.assertRaises(UserError):
            claim.action_submit()
        # the supplier certificate cannot stand in for the company's own certificate
        claim.write({'certificate_ids': [(6, 0, supplier_cert.ids)]})
        self.assertIn('belongs to a supplier', claim.support_issues)
        # and the own certificate cannot stand in for the supplier's
        claim.write({'certificate_ids': [(6, 0, self.cert.ids)], 'supplier_certificate_ids': [(6, 0, self.cert.ids)]})
        self.assertIn("is the company's own", claim.support_issues)
        claim.write({'supplier_certificate_ids': [(6, 0, supplier_cert.ids)]})
        self.assertEqual(claim.support_state, 'supported', claim.support_issues)
        claim.action_submit()
        claim.with_user(self.safety_user).action_approve()
        self.assertEqual(supplier_cert.fp_supplier_claim_ids, claim)
        self.assertEqual(supplier_cert.fp_claim_count, 1)
        self.assertEqual(self.juice.fp_certificate_ids, self.cert | supplier_cert)
        # renewing the supplier certificate keeps the claim supported
        ctx = supplier_cert.with_user(self.safety_user).action_renew()['context']
        self.assertEqual(ctx['default_fp_holder'], 'supplier')
        self.assertEqual(ctx['default_fp_partner_id'], self.supplier.id)
        renewal = self._supplier_cert(previous_id=supplier_cert.id)
        self.assertEqual(claim.supplier_certificate_ids, renewal)
        self.assertEqual(claim.state, 'approved')
        # the supplier certificate is cancelled: the claim is suspended at once
        renewal.action_cancel()
        self.assertEqual(claim.state, 'suspended')
        self.assertIn('is no longer active', claim.suspension_reason)

    def test_manufacturing_without_supplier_certificate_rule(self):
        self.env.company.fp_business_type = 'manufacturing'
        self.organic.supplier_certificate_required = False
        claim = self._claim()
        self.assertFalse(claim.supplier_certificate_required)
        self.assertEqual(claim.support_state, 'supported', claim.support_issues)

    def test_distribution_needs_one_certificate(self):
        supplier_cert = self._supplier_cert()
        claim = self._claim(cert=supplier_cert)
        self.assertFalse(claim.supplier_certificate_required)
        self.assertEqual(claim.support_state, 'supported', "a distributor relies on the producer's certificate")
        claim.action_submit()
        claim.with_user(self.safety_user).action_approve()
        # turning into a manufacturer: the producer's certificate alone no longer supports the claim
        self.env.company.fp_business_type = 'manufacturing'
        self.assertEqual(claim.state, 'suspended')
        self.assertIn('belongs to a supplier', claim.suspension_reason)

    def test_supplier_certificate_needs_the_supplier(self):
        with self.assertRaisesRegex(ValidationError, 'Select the supplier'):
            self._supplier_cert(fp_partner_id=False)
        self.assertEqual(self.cert.fp_holder, 'own', "a certificate is the company's own by default")

    def test_certificate_document_is_required(self):
        values = {'name': 'Halal', 'item_type': 'certificate', 'expiry_date': self.today + timedelta(days=90),
                  'fp_scheme_id': self.env.ref('fp_safety.scheme_halal').id}
        items = self.env['fp.compliance.item'].with_user(self.safety_user)
        with self.assertRaisesRegex(ValidationError, 'Attach the certificate document'):
            items.create(dict(values))
        cert = items.create(dict(values, fp_document_ids=self._cert_doc_cmd()))
        with self.assertRaisesRegex(ValidationError, 'Attach the certificate document'):
            cert.fp_document_ids = [(5, 0, 0)]
        form = Form(items, view='fp_safety.fp_certification_view_form')
        form.fp_scheme_id = self.env.ref('fp_safety.scheme_halal')
        with self.assertRaisesRegex(ValidationError, 'Attach the certificate document'):
            form.save()
        # other kinds of items (licence, audit...) need no document
        licence = items.create({'name': 'FSSAI licence', 'item_type': 'licence',
                                'expiry_date': self.today + timedelta(days=90)})
        self.assertFalse(licence.fp_document_ids)

    def test_product_lists_the_certificates_its_claims_use(self):
        self.assertNotIn('fp_product_tmpl_ids', self.cert._fields)
        self.assertFalse(self.juice.fp_certificate_ids)
        self._claim()
        self.juice.invalidate_recordset(['fp_certificate_ids'])
        self.assertEqual(self.juice.fp_certificate_ids, self.cert)
        self.assertFalse(self.drink.fp_certificate_ids)

    def test_renewal_keeps_history_and_moves_claims(self):
        claim = self._approved()
        action = self.cert.with_user(self.safety_user).action_renew()
        ctx = action['context']
        self.assertEqual(ctx['default_fp_scheme_id'], self.cert.fp_scheme_id.id)
        renewal_form = Form(self.env['fp.compliance.item'].with_user(self.safety_user).with_context(ctx))
        self.assertFalse(renewal_form.fp_document_ids, "a renewal needs the new certificate, not the old one")
        renewal_form.fp_document_ids.add(self._cert_doc())
        renewal = renewal_form.save()
        self.assertEqual(self.cert.state, 'renewed')
        self.assertEqual(renewal.previous_id, self.cert)
        self.assertEqual(claim.certificate_ids, renewal)
        self.assertEqual(renewal.fp_claim_ids, claim)
        self.assertEqual(claim.state, 'approved', "a renewal must not interrupt the claim")
        self.assertEqual(renewal.fp_history_count, 2)
        history = renewal.action_fp_view_history()
        self.assertEqual(set(history['domain'][0][2]), {self.cert.id, renewal.id})
        self.assertEqual(renewal.fp_claim_count, 1)
        self.assertEqual(renewal.action_fp_view_claims()['domain'], [('id', 'in', claim.ids)])

    # ------------------------------------------------------------------
    # Claim workflow
    # ------------------------------------------------------------------
    def test_claim_approval_adds_mark_and_label_claim(self):
        claim = self._claim()
        self.assertTrue(claim.name.startswith('CLM/'))
        self.assertEqual(claim.support_state, 'supported')
        claim.action_submit()
        self.assertEqual(claim.state, 'submitted')
        self.assertEqual(claim.submitted_by_id, self.qc_user)
        with self.assertRaises(AccessError):
            claim.with_user(self.qc_user).action_approve()
        self.assertFalse(claim.with_user(self.qc_user).can_approve)
        self.assertTrue(claim.with_user(self.safety_user).can_approve)
        claim.with_user(self.safety_user).action_approve()
        self.assertEqual(claim.state, 'approved')
        self.assertEqual(claim.approved_by_id, self.safety_user)
        self.assertEqual(claim.next_review_date, self.today.replace(year=self.today.year + 1))
        self.assertEqual(claim.review_ids.mapped('action'), ['approve', 'submit'])
        self.assertIn(self.mark_organic, self.juice.fp_dietary_mark_ids)
        self.assertEqual(self.juice._fp_declarable_claims(), claim)
        self.assertEqual(self.juice.fp_label_claim_ids, claim)
        self.assertFalse(self.juice.fp_unsupported_mark_ids)
        self.assertTrue(self.env['fp.gate'].check('label_check', self.juice)['passed'])
        self.assertTrue(self.env['fp.gate'].check('label_check', self.juice.product_variant_id)['passed'])

    def test_submitter_cannot_approve_own_claim(self):
        claim = self._claim(user=self.safety_user)
        claim.with_user(self.safety_user).action_submit()
        self.assertFalse(claim.with_user(self.safety_user).can_approve)
        with self.assertRaises(UserError):
            claim.with_user(self.safety_user).action_approve()

    def test_submit_needs_a_valid_certificate(self):
        claim = self._claim(cert=False)
        self.assertEqual(claim.support_state, 'unsupported')
        self.assertIn('valid certificate of Organic', claim.support_issues)
        with self.assertRaises(UserError):
            claim.action_submit()
        fssc = self.env['fp.compliance.item'].create({
            'name': 'FSSC', 'item_type': 'certificate', 'expiry_date': self.today + timedelta(days=90),
            'fp_document_ids': self._cert_doc_cmd(),
            'fp_scheme_id': self.env.ref('fp_safety.scheme_fssc22000').id,
        })
        claim.certificate_ids = fssc
        self.assertIn('not of an accepted scheme', claim.support_issues)
        with self.assertRaises(UserError):
            claim.action_submit()
        # a valid certificate next to a wrong one is enough; the wrong one only warns
        claim.certificate_ids = fssc | self.cert
        self.assertEqual(claim.support_state, 'at_risk')
        claim.action_submit()
        other = self._claim(product=self.drink)
        self.assertEqual(other.support_state, 'supported', "the claim, not the certificate, picks the product")

    def test_certificate_selected_on_the_claim(self):
        claim = self._claim(cert=False)
        fssc = self.env['fp.compliance.item'].create({
            'name': 'FSSC', 'item_type': 'certificate', 'expiry_date': self.today + timedelta(days=90),
            'fp_document_ids': self._cert_doc_cmd(),
            'fp_scheme_id': self.env.ref('fp_safety.scheme_fssc22000').id})
        offered = self.env['fp.compliance.item'].search(
            [('item_type', '=', 'certificate'), ('state', '=', 'active'), ('fp_scheme_id', 'in', claim.accepted_scheme_ids.ids)])
        self.assertIn(self.cert, offered)
        self.assertNotIn(fssc, offered, "only certificates of the accepted schemes are offered")
        with Form(claim.with_user(self.qc_user)) as form:
            form.certificate_ids.add(self.cert)
        self.assertEqual(claim.support_state, 'supported')
        self.assertEqual(self.cert.fp_claim_ids, claim, "the certificate shows it on its Claims supported tab")

    def test_certificate_links_claims_from_its_tab(self):
        claim = self._claim(cert=False)
        self.assertIn("select it in Certificates", claim.support_issues)
        cert = self.cert.with_user(self.safety_user)
        with Form(cert, view='fp_safety.fp_certification_view_form') as form:
            form.fp_claim_ids.add(claim)
        self.assertEqual(claim.certificate_ids, self.cert)
        self.assertEqual(claim.support_state, 'supported')
        claim.action_submit()
        with self.assertRaisesRegex(UserError, 'Only a draft or suspended claim'):
            cert.write({'fp_claim_ids': [(3, claim.id)]})
        with self.assertRaises(UserError):
            claim.with_user(self.qc_user).write({'certificate_ids': [(5, 0, 0)]})

    def test_scheme_fills_the_certificate(self):
        warehouse = self.env['stock.warehouse'].search([], limit=1)
        scheme = self.env.ref('fp_safety.scheme_organic')
        scheme.write({'authority': 'Control Union', 'reminder_days': 45, 'responsible_id': self.safety_user.id,
                      'plant_id': warehouse.id})
        form = Form(self.env['fp.compliance.item'].with_user(self.safety_user),
                    view='fp_safety.fp_certification_view_form')
        form.fp_scheme_id = scheme
        self.assertEqual(form.name, 'New')
        self.assertEqual(form.issue_date, self.today)
        self.assertEqual(form.expiry_date, self.today.replace(year=self.today.year + 1))
        self.assertEqual(form.authority, 'Control Union')
        self.assertEqual(form.reminder_days, 45)
        self.assertEqual(form.responsible_id, self.safety_user)
        self.assertEqual(form.plant_id, warehouse)
        form.fp_scheme_id = self.env.ref('fp_safety.scheme_fssc22000')
        self.assertEqual(form.authority, 'Foundation FSSC', "falls back to the standard owner")
        form.fp_document_ids.add(self._cert_doc())
        self.assertTrue(form.save().name.startswith('FSSC22000/'))

    def test_document_validity(self):
        claim = self._claim(claim_type=self.vegan, doc=False)
        self.assertIn('Attach the supporting document', claim.support_issues)
        attachment = self._doc()
        claim.with_user(self.qc_user).write({'document_ids': [(6, 0, attachment.ids)],
                                             'document_valid_until': self.today + timedelta(days=10)})
        self.assertEqual(claim.support_state, 'at_risk')
        claim.document_valid_until = self.today - timedelta(days=1)
        self.assertEqual(claim.support_state, 'unsupported')
        self.assertIn('expired on', claim.support_issues)
        claim.document_valid_until = False
        self.assertEqual(claim.support_state, 'supported')
        self.assertNotIn('fp.claim.evidence', self.env)

    def test_reject_with_reason_and_resubmit(self):
        claim = self._claim()
        claim.action_submit()
        action = claim.with_user(self.safety_user).action_open_reject()
        wizard = self.env['fp.claim.reason.wizard'].with_user(self.safety_user).with_context(
            action['context']).create({'reason': 'Wording not allowed'})
        wizard.action_confirm()
        self.assertEqual(claim.state, 'draft')
        self.assertEqual(claim.review_ids[0].action, 'reject')
        self.assertEqual(claim.review_ids[0].reason, 'Wording not allowed')
        self.assertTrue(claim.activity_ids.filtered(lambda a: a.user_id == self.qc_user))
        claim.claim_text = 'Organic'
        claim.action_submit()
        claim.with_user(self.safety_user).action_approve()
        self.assertEqual(claim.state, 'approved')

    def test_one_open_claim_per_product_and_type(self):
        claim = self._claim()
        with self.assertRaises(UserError):
            self._claim()
        claim.with_user(self.safety_user).action_withdraw('Product discontinued')
        self.assertEqual(claim.state, 'withdrawn')
        self.assertTrue(self._claim())

    # ------------------------------------------------------------------
    # Integration: certificates and lab results
    # ------------------------------------------------------------------
    def test_expired_certificate_suspends_claim(self):
        claim = self._approved()
        with freeze_time(self.cert.expiry_date + timedelta(days=1)):
            self.env['fp.product.claim']._cron_fp_reassess_claims()
            self.assertEqual(claim.state, 'suspended')
            self.assertIn('expired', claim.suspension_reason)
            self.assertEqual(claim.review_ids[0].action, 'auto_suspend')
            self.assertNotIn(self.mark_organic, self.juice.fp_dietary_mark_ids)
            self.assertFalse(self.juice._fp_declarable_claims())
            self.assertTrue(claim.activity_ids.filtered(lambda a: a.user_id == self.safety_user),
                            "Food Safety is alerted")

    def test_certificate_due_puts_claim_at_risk(self):
        claim = self._approved()
        with freeze_time(self.cert.reminder_date + timedelta(days=1)):
            claim.invalidate_recordset(['support_state'])
            self.assertEqual(claim.support_state, 'at_risk')
            self.env['fp.product.claim']._cron_fp_reassess_claims()
            self.assertEqual(claim.state, 'approved')
            self.assertIn(claim, self.env['fp.product.claim'].search([('support_state', '=', 'at_risk')]))
            self.assertEqual(self.juice._fp_declarable_claims(), claim)

    def test_cancelled_certificate_suspends_at_once(self):
        claim = self._approved()
        self.cert.with_user(self.safety_user).action_cancel()
        self.assertEqual(claim.state, 'suspended')
        self.assertNotIn(self.mark_organic, self.juice.fp_dietary_mark_ids)
        self.assertFalse(self.juice._fp_declarable_claims())
        # a new valid certificate restores the support; the claim is reviewed again before use
        new_cert = self.cert.copy({'name': 'Organic certificate 2'})
        claim.with_user(self.qc_user).certificate_ids = new_cert
        claim.with_user(self.qc_user).action_submit()
        self.assertFalse(claim.suspension_reason)
        claim.with_user(self.safety_user).action_approve()
        self.assertEqual(claim.state, 'approved')
        self.assertIn(self.mark_organic, self.juice.fp_dietary_mark_ids)

    def test_claim_type_comes_from_the_product_marks(self):
        claim_model = self.env['fp.product.claim'].with_user(self.qc_user)
        self.drink.fp_dietary_mark_ids = [(6, 0, self.env.ref('fp_base.mark_vegan').ids)]
        form = Form(claim_model)
        form.product_tmpl_id = self.drink
        self.assertEqual(form.product_mark_ids[:], self.env.ref('fp_base.mark_vegan'))
        offered = self.env['fp.claim.type'].search([('mark_id', 'in', self.drink.fp_dietary_mark_ids.ids)])
        self.assertEqual(offered, self.vegan)
        form.claim_type_id = self.vegan
        self.assertEqual(form.save().claim_type_id, self.vegan)
        with self.assertRaisesRegex(UserError, 'does not carry the Organic mark'):
            claim_model.create({'claim_type_id': self.organic.id, 'product_tmpl_id': self.drink.id})
        claim = self._claim(claim_type=self.vegan, product=self.juice)
        with self.assertRaisesRegex(UserError, 'does not carry'):
            claim.with_user(self.qc_user).write({'product_tmpl_id': self.env['product.template'].create(
                {'name': 'Plain water', 'fp_is_food': True}).id})
        self.assertTrue(self.env.ref('fp_safety.claim_type_vegetarian').mark_id)
        self.assertNotIn('fp.claim.type.rule', self.env)

    def test_label_gate_blocks_marks_without_approved_claim(self):
        self.drink.fp_dietary_mark_ids = [(4, self.mark_organic.id), (4, self.env.ref('fp_base.mark_vegetarian').id)]
        result = self.env['fp.gate'].check('label_check', self.drink)
        self.assertFalse(result['passed'])
        self.assertEqual([f['rule'] for f in result['failures']], ['claim_not_approved', 'claim_not_approved'])
        self.assertEqual(self.drink.fp_unsupported_mark_ids, self.mark_organic | self.env.ref('fp_base.mark_vegetarian'))
        with self.assertRaises(UserError):
            self.env['fp.gate'].enforce('label_check', self.drink)
        self.assertTrue(self.env['fp.gate'].check('label_check', self.env['res.partner'].browse())['passed'])

    # ------------------------------------------------------------------
    # Periodic review, revision, withdrawal
    # ------------------------------------------------------------------
    def test_periodic_review_due_and_confirm(self):
        claim = self._approved()
        # the certificate was extended in the meantime
        self.cert.write({'expiry_date': claim.next_review_date + timedelta(days=300)})
        with freeze_time(claim.next_review_date):
            self.env['fp.product.claim']._cron_fp_reassess_claims()
            self.assertEqual(claim.state, 'approved')
            self.assertTrue(claim.activity_ids.filtered(lambda a: a.user_id == self.safety_user))
            self.assertIn(claim, self.env['fp.product.claim'].search([('next_review_date', '<=', fields.Date.today())]))
            with self.assertRaises(AccessError):
                claim.with_user(self.qc_user).action_confirm_review()
            claim.with_user(self.safety_user).action_confirm_review()
            self.assertEqual(claim.next_review_date, fields.Date.today().replace(year=fields.Date.today().year + 1))
            self.assertEqual(claim.review_ids[0].action, 'review')

    def test_revise_and_suspend_remove_mark(self):
        claim = self._approved()
        claim.with_user(self.safety_user).action_suspend('Supplier fraud alert')
        self.assertEqual(claim.state, 'suspended')
        self.assertNotIn(self.mark_organic, self.juice.fp_dietary_mark_ids)
        claim.with_user(self.qc_user).action_revise('New wording')
        self.assertEqual(claim.state, 'draft')
        claim.with_user(self.qc_user).claim_text = 'Organic mango'
        claim.action_submit()
        claim.with_user(self.safety_user).action_approve()
        claim.with_user(self.qc_user).action_revise('Change wording again')
        self.assertNotIn(self.mark_organic, self.juice.fp_dietary_mark_ids)
        self.assertEqual(claim.review_ids.mapped('action')[:2], ['revise', 'approve'])
        for action in ('action_open_suspend', 'action_open_withdraw', 'action_open_revise'):
            self.assertEqual(getattr(claim, action)()['res_model'], 'fp.claim.reason.wizard')

    # ------------------------------------------------------------------
    # Guards and access
    # ------------------------------------------------------------------
    def test_workflow_fields_cannot_be_forged(self):
        claim = self._claim()
        with self.assertRaises(UserError):
            claim.with_user(self.qc_user).write({'state': 'approved'})
        with self.assertRaises(UserError):
            claim.with_user(self.qc_user).with_context(fp_claim_system_write=True).write(
                {'approved_by_id': self.qc_user.id})
        with self.assertRaises(UserError):
            self.env['fp.product.claim'].with_user(self.qc_user).create({
                'claim_type_id': self.vegan.id, 'product_tmpl_id': self.juice.id, 'state': 'approved'})
        claim.action_submit()
        with self.assertRaises(UserError):
            claim.with_user(self.qc_user).write({'product_tmpl_id': self.drink.id})
        with self.assertRaises(UserError):
            claim.with_user(self.qc_user).write({'certificate_ids': [(5, 0, 0)]})
        with self.assertRaises(UserError):
            claim.with_user(self.qc_user).write({'document_valid_until': self.today})
        with self.assertRaises(UserError):
            claim.unlink()
        draft = self._claim(claim_type=self.vegan)
        draft.with_user(self.qc_user).unlink()
        self.assertFalse(draft.exists())

    def test_approval_history_is_append_only(self):
        claim = self._approved()
        row = claim.review_ids[:1]
        with self.assertRaises(UserError):
            row.with_user(self.safety_user).write({'reason': 'x'})
        with self.assertRaises(UserError):
            row.write({'reason': 'x'})
        with self.assertRaises(UserError):
            row.with_user(self.env.ref('base.user_admin')).unlink()
        with self.assertRaises(AccessError):
            self.env['fp.claim.review'].with_user(self.qc_user).create({
                'claim_id': claim.id, 'action': 'approve', 'user_id': self.qc_user.id})

    def test_user_reads_masters_but_cannot_change_them(self):
        claim_types = self.env['fp.claim.type'].with_user(self.qc_user)
        self.assertTrue(claim_types.search([]))
        with self.assertRaises(AccessError):
            claim_types.create({'name': 'x', 'code': 'x_claim'})
        with self.assertRaises(AccessError):
            self.env['fp.certification.scheme'].with_user(self.qc_user).search([], limit=1).write({'name': 'x'})
        with self.assertRaises(AccessError):
            self.cert.with_user(self.qc_user).write({'name': 'x'})
        self.env['fp.claim.type'].with_user(self.safety_user).create({
            'name': 'High protein', 'code': 'high_protein', 'category': 'nutrition',
        })

    def test_claim_type_rules_validation(self):
        with self.assertRaises(Exception):
            self.env['fp.claim.type'].create({'name': 'Halal 2', 'code': 'halal2', 'requires_certification': True})
        sugar_free = self._claim(claim_type=self.sugar_free, product=self.drink)
        self.assertEqual(sugar_free.support_state, 'supported', "a document is enough without a certificate")

    def test_menus_and_feature_switch(self):
        menus = self.env['ir.ui.menu']
        for user in (self.safety_user, self.qc_user):
            visible = menus.with_user(user)._visible_menu_ids()
            for xmlid in ('menu_fp_certifications', 'menu_fp_product_claims'):
                self.assertIn(self.env.ref('fp_safety.%s' % xmlid).id, visible)
        self.assertEqual(self.env.ref('fp_safety.menu_fp_certifications').parent_id,
                         self.env.ref('fp_base.menu_fp_sec_compliance'))
        settings = self.env['res.config.settings'].create({'group_fp_safety_claims': False})
        settings.execute()
        self.safety_user.invalidate_recordset()
        visible = menus.with_user(self.safety_user)._visible_menu_ids()
        self.assertNotIn(self.env.ref('fp_safety.menu_fp_product_claims').id, visible)

    def test_forms_open_for_users(self):
        claim = self._claim()
        with Form(claim.with_user(self.qc_user)) as form:
            form.claim_text = 'Organic juice'
        Form(self.cert.with_user(self.safety_user))
        Form(self.organic.with_user(self.safety_user))
        product_form = Form(self.juice.with_user(self.qa_user))
        self.assertEqual(product_form.fp_claim_count, 1)
        self.assertEqual(self.juice.action_fp_view_claims()['domain'], [('product_tmpl_id', '=', self.juice.id)])

    def test_label_check_on_a_lot_reads_its_product(self):
        self._approved()
        lot = self.env['stock.lot'].create({'name': 'MJ-001', 'product_id': self.juice.product_variant_id.id})
        self.assertTrue(self.env['fp.gate'].check('label_check', lot)['passed'])
        self.juice.fp_dietary_mark_ids = [(4, self.env.ref('fp_base.mark_vegan').id)]
        failures = self.env['fp.gate'].check('label_check', lot)['failures']
        self.assertEqual(len(failures), 1)
        self.assertIn('Vegan', failures[0]['message'])

    def test_certifications_menu_offers_only_certification_and_audit(self):
        action = self.env.ref('fp_safety.fp_certification_action')
        self.assertEqual(action.domain, "[('item_type', 'in', ('certificate', 'audit'))]")
        form_view = self.env.ref('fp_safety.fp_certification_view_form')
        self.assertEqual(action.view_ids.filtered(lambda v: v.view_mode == 'form').view_id, form_view)
        self.assertEqual([key for key, _label in self.env['fp.compliance.item']._fields['fp_record_type'].selection],
                         ['certificate', 'audit'])
        form = Form(self.env['fp.compliance.item'].with_user(self.safety_user).with_context(default_item_type='certificate'),
                    view=form_view)
        self.assertEqual(form.fp_record_type, 'certificate')
        form.fp_record_type = 'audit'
        form.name = 'Organic surveillance audit'
        form.expiry_date = self.today + timedelta(days=60)
        audit = form.save()
        self.assertEqual(audit.item_type, 'audit')
        self.assertFalse(audit.fp_scheme_id)
        with self.assertRaises(ValidationError, msg="a certification needs its document"):
            audit.fp_record_type = 'certificate'
        audit.fp_document_ids = self._cert_doc_cmd()
        audit.fp_record_type = 'certificate'
        self.assertEqual(audit.item_type, 'certificate')
        licence = self.env['fp.compliance.item'].create({
            'name': 'FSSAI licence', 'item_type': 'licence', 'expiry_date': self.today + timedelta(days=60)})
        self.assertFalse(licence.fp_record_type)
        self.assertNotIn(licence, self.env['fp.compliance.item'].search(eval(action.domain)))
