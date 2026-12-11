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
#############################################################################
{
    'name': 'Pharmaceutical ERP — Finished Goods Distribution',
    'version': '20.0.1.2.0',
    'category': 'Manufacturing',
    'summary': 'Customer Registration, Storage Controls, Expiry Disposal & Sale Order Enforcement for Pharmaceutical ERP',
    'description': """
Pharmaceutical Distribution Management
=======================================
- Model 'customer' for onboarding pharmaceutical clients with type selection.
- Mandatory license criteria and document uploads based on customer type (Pharmacy, Hospital, Wholesaler, Manufacturer, Research, etc.).
- Supporting documents section for non-mandatory uploads such as GST, PAN Card, etc.
- Multi-stage approval workflow: Draft -> Waiting for Customer Action -> Approval Pending -> Approved / Rejected with web ribbons.
- Customer portal for secure upload and status tracking.
- Sale Order enforcement: Only approved pharmaceutical customers appear in the sale order customer dropdown.
- Product temperature storage parameters with conditional visibility.
- Automated Expired Product Disposal: Automatically moves expired products to the warehouse disposal location and displays 'This Lot is Expired' ribbon on the lot.
    """,
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': 'https://www.cybrosys.com',
    'depends': [
        'pharmaceutical_base',
        'sale_management',
        'sale_stock',
        'stock',
        'product_expiry',
        'account',
        'website',
        'portal',
        'mail',
        'survey',
        'pharma_traceability_coa',
    ],
    'data': [
        'security/ir.access.csv',
        'data/pharma_license_scope_data.xml',
        'data/pharma_storage_data.xml',
        'data/ir_sequence_data.xml',
        'data/mail_template_data.xml',
        'data/ir_cron_data.xml',
        'views/customer_views.xml',
        'views/pharma_license_scope_views.xml',
        'views/res_partner_views.xml',
        'views/sale_order_views.xml',
        'views/product_template_views.xml',
        'views/stock_lot_views.xml',
        'views/stock_warehouse_views.xml',
        'views/res_config_settings_views.xml',
        'views/stock_picking_views.xml',
        'views/account_move_views.xml',
        'views/delivery_slip_report_views.xml',
        'views/invoice_report_views.xml',
        'views/package_report_views.xml',
        'views/portal_templates.xml',
        'views/menus.xml',
    ],
    'demo': [
        'demo/pharma_released_stock_demo.xml',
    ],
    'license': 'LGPL-3',
}
