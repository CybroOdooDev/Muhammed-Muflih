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

{
    "name": "Real Estate - Property Foundation",
    "version": "20.0.1.0.0",
    "category": "Real Estate",
    "summary": "Property hierarchy, units, ownership, partner extensions, root menu",
    "description": """
Real Estate - Property Foundation
==================================
Foundational master data and property operations backbone for the GCC Real Estate Suite in Odoo 20.

Key Features
------------
* 4-level property hierarchy: Community -> Building -> Floor -> Unit
* Property classifications, residential/commercial unit types, and area tracking (sq ft / m²)
* Priority-driven unit status workflow with manual block/unblock wizards
* Unit split and merge wizards with area conservation validation and lineage tracking
* Joint-ownership register with active share calculation and 100% validation for sold units
* Parking bay management (covered, open, and EV bays) allocated to units or rentable separately
* GCC partner extensions including Arabic name, ID/Iqama/Passport/CR details, and owned unit tracking
* Optional automatic analytic account provisioning under the Property analytic plan
    """,
    "author": "Cybrosys Techno Solutions",
    "company": "Cybrosys Techno Solutions",
    "maintainer": "Cybrosys Techno Solutions",
    "website": "https://www.cybrosys.com",
    "license": "LGPL-3",
    "depends": [
        "mail",
        "analytic",
        "account",
        "uom",
    ],
    "data": [
        "security/rem_base_security.xml",
        "security/ir.access.csv",
        "data/ir_sequence_data.xml",
        "data/rem_unit_type_data.xml",
        "data/rem_amenity_data.xml",
        "wizards/rem_unit_split_wizard_views.xml",
        "wizards/rem_unit_merge_wizard_views.xml",
        "wizards/rem_unit_block_wizard_views.xml",
        "views/rem_community_views.xml",
        "views/rem_building_views.xml",
        "views/rem_floor_views.xml",
        "views/rem_unit_views.xml",
        "views/rem_parking_bay_views.xml",
        "views/rem_config_views.xml",
        "views/res_partner_views.xml",
        "views/res_config_settings_views.xml",
        "views/menus.xml",
    ],
    "demo": [
        "demo/rem_base_demo.xml",
    ],
    "images": [
        "static/description/banner.jpg",
    ],
    "installable": True,
    "application": True,
}
