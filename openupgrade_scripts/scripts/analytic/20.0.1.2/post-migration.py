# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from openupgradelib import openupgrade


@openupgrade.migrate()
def migrate(env, version):
    openupgrade.load_data(env, "analytic", "20.0.1.2/noupdate_changes.xml")
    openupgrade.delete_record_translations(
        env.cr, "analytic", ["analytic_plan_projects"], ["name"]
    )
