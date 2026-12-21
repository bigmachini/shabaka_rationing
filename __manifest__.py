# -*- coding: utf-8 -*-
{
    'name': "Shabaka Water Rationing",
    'summary': "Daily per-meter consumption limits: close the valve at the limit, reopen at midnight",
    'author': "Bigmachini",
    'website': "https://bigmachini.net",
    'license': 'LGPL-3',
    'category': 'Uncategorized',
    'version': '0.1',
    'depends': ['shabaka_water', 'shabaka_partner', 'queue_job'],
    'data': [
        'security/ir.model.access.csv',
        'views/ration_plan.xml',
        'views/ration_event.xml',
        'views/enroll_wizard.xml',
        'views/res_config_settings.xml',
        'views/menu.xml',
        'data/cron_ration.xml',
    ],
}
