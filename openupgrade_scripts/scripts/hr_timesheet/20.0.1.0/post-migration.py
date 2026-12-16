# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from openupgradelib import openupgrade

from odoo.addons.project import _check_exists_collaborators_for_project_sharing


@openupgrade.migrate()
def migrate(env, version):
    # among others deactivates project.account_analytic_line_rule_manager, which
    # project creates active (a new install of hr_timesheet does the same)
    openupgrade.load_data(env, "hr_timesheet", "20.0.1.0/noupdate_changes.xml")
    # the timesheet portal rule follows the project sharing rules
    _check_exists_collaborators_for_project_sharing(env)
