.. |license| image:: https://img.shields.io/badge/license-LGPL--3-blue.svg
    :target: http://www.gnu.org/licenses/lgpl-3.0-standalone.html
    :alt: License: LGPL-3

.. |odoo| image:: https://img.shields.io/badge/Odoo-20.0-875A7B.svg
    :target: https://www.odoo.com
    :alt: Odoo 20.0

.. |maintainer| image:: https://img.shields.io/badge/maintainer-Cybrosys-875A7B.svg
    :target: https://cybrosys.com
    :alt: Maintainer: Cybrosys Techno Solutions

|license| |odoo| |maintainer|

Advanced Subscription Management
================================

Manage recurring subscriptions, automated billing cycles, dunning retries,
self-service portal actions, and subscription analytics dashboards in Odoo 20.0.

Key Features
------------

* Full Subscription Lifecycle Management (draft, active, paused, blocked, churned, renewed, cancelled)
* Advanced MRR, ARR, Churn, and Retention Analytics Dashboard
* Customer Self-Service Website Pricing, Checkout, and Portal Management
* Mid-Cycle Prorated Seat Upgrades, Ramp Pricing Rules, and Metered Usage Lines
* Seamless Subscription Upsell and Renewal Quotations
* Multi-Stage Dunning Engine with Email and UltraMsg WhatsApp Alerts
* Comprehensive Cohort Retention and MRR Breakdown Reporting

Installation
------------

* No external Python package dependencies are required beyond standard Odoo 20.0 dependencies.
* Install the ``advanced_subscription_management`` addon from the Odoo Apps menu.

Configuration
-------------

* Create recurring plans under **Subscriptions > Configuration > Subscription Plans**.
* Configure dunning plans and automated retry stages under **Subscriptions > Configuration > Dunning Plans**.
* Set up an Odoo Payment Provider under **Accounting / Website > Configuration > Payment Providers** to enable checkout and saved-token auto-billing.
* Optionally configure UltraMsg WhatsApp credentials and templates under **Subscriptions > Configuration > Settings**.

License
-------

Lesser General Public License, Version 3 (LGPL v3).
(https://www.gnu.org/licenses/lgpl-3.0-standalone.html)

Company
-------

* `Cybrosys Techno Solutions <https://cybrosys.com/>`__

Contacts
--------

* Mail Contact: odoo@cybrosys.com
* Website: https://cybrosys.com

Maintainer
----------

.. image:: https://cybrosys.com/images/logo.png
   :target: https://cybrosys.com

This module is maintained by Cybrosys Technologies.

For support and more information, please visit `Our Website <https://cybrosys.com/>`__


