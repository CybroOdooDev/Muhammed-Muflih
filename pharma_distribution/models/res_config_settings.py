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
#    If not, see <https://www.gnu.org/licenses/>.
#
#############################################################################
"""Settings configuration for AI-assisted customer and vendor verification."""
import requests
from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError


class ResConfigSettings(models.TransientModel):
    """Extend Pharmaceutical ERP settings with vendor-neutral AI API verification settings."""
    _inherit = 'res.config.settings'

    pharma_ai_verification_enabled = fields.Boolean(
        string='Enable AI Customer & Vendor Verification',
        default=False,
        config_parameter='pharma_distribution.ai_verification_enabled',
        help='Use AI to check uploaded PDFs/images, expiry dates, and compliance answers for customer and vendor verifications.',
    )
    pharma_ai_api_key = fields.Char(
        string='AI API Key',
        config_parameter='pharma_distribution.ai_api_key',
        help='API key for your AI provider.',
    )
    pharma_ai_provider = fields.Char(
        string='Detected AI Provider',
        compute='_compute_pharma_ai_provider',
    )
    pharma_ai_model_id = fields.Many2one(
        comodel_name='pharma.ai.model',
        string='AI Model',
        config_parameter='pharma_distribution.ai_model_id',
        domain="[('provider', '=', pharma_ai_provider)]",
        help='Model fetched from your configured AI provider API key.',
    )
    pharma_ai_min_expiry_days = fields.Integer(
        string='Minimum Safe License Validity (Days)',
        default=30,
        config_parameter='pharma_distribution.ai_min_expiry_days',
        help='Optional expiry warning threshold (e.g. 30 days) for flagging licenses expiring soon during verification.',
    )

    @api.depends('pharma_ai_api_key')
    def _compute_pharma_ai_provider(self):
        """Derive provider code from the configured API key prefix for dynamic model filtering."""
        for rec in self:
            info = self._detect_ai_provider(rec.pharma_ai_api_key)
            rec.pharma_ai_provider = info['provider'] if info else ''

    @api.onchange('pharma_ai_api_key')
    def _onchange_pharma_ai_api_key_fetch_models(self):
        """Fetch available live models dynamically when a valid API key is entered."""
        for rec in self:
            info = rec._detect_ai_provider(rec.pharma_ai_api_key)
            if not info:
                rec.pharma_ai_model_id = False
                continue
            if rec.pharma_ai_model_id and rec.pharma_ai_model_id.provider != info['provider']:
                rec.pharma_ai_model_id = False
            key = (rec.pharma_ai_api_key or '').strip()
            if len(key) < 12:
                continue
            try:
                response = requests.get(info['test_url'], headers=info['headers'], timeout=8)
                if response.status_code == 200:
                    data = response.json()
                    models, default_rec = self.env['pharma.ai.verification.service'].sync_provider_models(
                        info['provider'], data
                    )
                    if models and (not rec.pharma_ai_model_id or rec.pharma_ai_model_id not in models):
                        rec.pharma_ai_model_id = default_rec
            except Exception:
                pass

    @staticmethod
    def _detect_ai_provider(api_key):
        """Infer provider metadata and connection test request details from the API key prefix."""
        key = (api_key or '').strip()
        if key.startswith('sk-ant-'):
            return {
                'provider': 'claude',
                'label': 'Anthropic Claude',
                'test_url': 'https://api.anthropic.com/v1/models',
                'headers': {
                    'x-api-key': key,
                    'anthropic-version': '2023-06-01',
                },
            }
        if key.startswith('sk-or-'):
            return {
                'provider': 'openrouter',
                'label': 'OpenRouter',
                'test_url': 'https://openrouter.ai/api/v1/models',
                'headers': {'Authorization': f'Bearer {key}'},
            }
        if key.startswith('AIza'):
            return {
                'provider': 'gemini',
                'label': 'Google Gemini',
                'test_url': 'https://generativelanguage.googleapis.com/v1beta/models',
                'headers': {'x-goog-api-key': key},
            }
        if key.startswith('gsk_'):
            return {
                'provider': 'groq',
                'label': 'Groq',
                'test_url': 'https://api.groq.com/openai/v1/models',
                'headers': {'Authorization': f'Bearer {key}'},
            }
        if key.startswith('xai-'):
            return {
                'provider': 'xai',
                'label': 'xAI Grok',
                'test_url': 'https://api.x.ai/v1/models',
                'headers': {'Authorization': f'Bearer {key}'},
            }
        if key.startswith('sk-'):
            return {
                'provider': 'openai',
                'label': 'OpenAI',
                'test_url': 'https://api.openai.com/v1/models',
                'headers': {'Authorization': f'Bearer {key}'},
            }
        return None

    def set_values(self):
        """Validate AI settings when AI Customer & Vendor Verification is enabled."""
        for rec in self:
            if rec.pharma_ai_verification_enabled:
                api_key = (rec.pharma_ai_api_key or '').strip()
                if not api_key:
                    raise ValidationError(self.env._(
                        'Please enter an AI API Key when AI Customer & Vendor Verification is enabled.'
                    ))
                if rec.pharma_ai_min_expiry_days < 0:
                    raise ValidationError(self.env._(
                        'Minimum Safe License Validity (Days) cannot be negative.'
                    ))
        res = super().set_values()
        params = self.env['ir.config_parameter'].sudo()
        for rec in self:
            info = rec._detect_ai_provider(rec.pharma_ai_api_key)
            provider = info['provider'] if info else ''
            if rec.pharma_ai_model_id and (not provider or rec.pharma_ai_model_id.provider == provider):
                params.set_str('pharma_distribution.ai_model', rec.pharma_ai_model_id.model_code)
            else:
                params.set_str('pharma_distribution.ai_model', '')
        return res

    def action_test_ai_connection(self):
        """Auto-detect the AI provider from the entered API key and verify connectivity."""
        self.ensure_one()
        api_key = (self.pharma_ai_api_key or '').strip()
        if not api_key:
            raise UserError(self.env._('Please enter an AI API Key before testing the connection.'))

        provider_info = self._detect_ai_provider(api_key)
        if not provider_info:
            raise UserError(self.env._(
                'Could not auto-detect an AI provider from this key format. '
                'Supported auto-detected keys include OpenAI (sk-), Google Gemini (AIza), '
                'Claude (sk-ant-), OpenRouter (sk-or-), Groq (gsk_), and xAI (xai-).'
            ))

        try:
            response = requests.get(
                provider_info['test_url'],
                headers=provider_info['headers'],
                timeout=10,
            )
        except requests.RequestException as exc:
            raise UserError(self.env._(
                'Could not reach %(provider)s API: %(error)s',
                provider=provider_info['label'],
                error=str(exc),
            )) from exc

        if response.status_code != 200:
            err_msg = response.text[:300]
            try:
                err_data = response.json()
                err_msg = (
                    (err_data.get('error') or {}).get('message')
                    if isinstance(err_data.get('error'), dict)
                    else err_data.get('message')
                ) or err_msg
            except ValueError:
                pass
            raise UserError(self.env._(
                '%(provider)s connection failed (HTTP %(code)s): %(message)s',
                provider=provider_info['label'],
                code=response.status_code,
                message=err_msg,
            ))

        loaded_count = 0
        try:
            resp_json = response.json()
            models, default_rec = self.env['pharma.ai.verification.service'].sync_provider_models(
                provider_info['provider'], resp_json
            )
            loaded_count = len(models)
            if models and (not self.pharma_ai_model_id or self.pharma_ai_model_id not in models):
                self.pharma_ai_model_id = default_rec
        except ValueError:
            pass

        msg = (
            self.env._(
                'Verified %(provider)s API credentials and loaded %(count)s model(s).',
                provider=provider_info['label'],
                count=loaded_count,
            )
            if loaded_count
            else self.env._('Verified %(provider)s API credentials successfully.', provider=provider_info['label'])
        )

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': self.env._('AI Connection Successful'),
                'message': msg,
                'type': 'success',
                'sticky': False,
            },
        }
