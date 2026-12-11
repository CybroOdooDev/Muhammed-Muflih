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


def migrate(cr, version):
    """Ensure always-required pharmacy document criteria remain ticked on existing records."""
    cr.execute("""
        UPDATE customer_document_criterion
           SET is_selected = TRUE
         WHERE name IN (
             'Retail Pharmacy / Drug Sale Licence',
             'Pharmacist Registration Certificate'
         )
           AND is_selected IS NOT TRUE
    """)

