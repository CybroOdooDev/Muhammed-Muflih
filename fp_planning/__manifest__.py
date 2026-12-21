# Part of Food Processing ERP Suite. See LICENSE file for full copyright and licensing details.
{
    'name': 'Food Processing Workforce Planning',
    'version': '20.0.1.0.0',
    'category': 'Manufacturing/Food Processing',
    'summary': 'Plant roles, workforce menus, shift rosters, crew-to-line assignments, and skills matrix',
    'description': """
Workforce Planning module of the Food Processing ERP Suite (fp_suite).

Reuses fp_safety's Work Shifts (fp.work.shift) and existing employee Plant, Area,
and Production Line fields, and plugs into Food Processing's Workforce and Costing
and Configuration menus.

Phase 1:
- Plant Role master (fp.plant.role) with default roles
- Employee Master extension inside the existing Food Safety tab on hr.employee
- Workforce menus under Operations > Workforce and Costing and Configuration > Workforce

Phase 2:
- Shift duration (net_hours) added to fp_safety's fp.work.shift
- Weekly Shift Roster (fp.shift.roster) with overlap & floor-eligibility checks, Publish, Day Off/Leave
- Copy Previous Week wizard
- Calendar, List, Form, Pivot views + My Shifts
""",
    'author': 'Food Processing ERP Suite',
    'license': 'LGPL-3',
    'depends': ['fp_base', 'hr', 'fp_safety'],
    'data': [
        'security/fp_planning_security.xml',
        'security/ir.access.csv',
        'data/fp_plant_role_data.xml',
        'wizard/fp_add_shift_wizard_views.xml',
        'wizard/fp_copy_roster_wizard_views.xml',
        'views/fp_plant_role_views.xml',
        'views/fp_work_shift_views.xml',
        'views/hr_employee_views.xml',
        'views/fp_shift_roster_views.xml',
        'views/fp_line_crew_template_views.xml',
        'views/fp_line_assignment_views.xml',
        'views/fp_planning_menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'fp_planning/static/src/js/shift_roster_calendar.js',
            'fp_planning/static/src/xml/shift_roster_calendar.xml',
        ],
    },
    'installable': True,
    'application': False,
    'auto_install': False,
}

