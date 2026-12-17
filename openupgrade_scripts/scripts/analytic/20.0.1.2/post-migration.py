# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from openupgradelib import openupgrade


def analytic_plan_projects_name(env):
    """
    The noupdate change renames the project plan from "Project"
    (addons/analytic/data/analytic_data.xml:14-15 @19.0) to "Project Plan"
    (addons/analytic/data/analytic_data.xml:13-14 @20.0). Users often rename this
    root plan: apply the change only while the plan has its v19 name
    """
    plan = env.ref("analytic.analytic_plan_projects", raise_if_not_found=False)
    if not plan:
        return
    env.cr.execute(
        "SELECT name->>'en_US' FROM account_analytic_plan WHERE id=%s", (plan.id,)
    )
    if env.cr.fetchone()[0] != "Project":
        return
    openupgrade.load_data(env, "analytic", "20.0.1.2/noupdate_changes.xml")
    openupgrade.delete_record_translations(
        env.cr, "analytic", ["analytic_plan_projects"], ["name"]
    )


@openupgrade.migrate()
def migrate(env, version):
    analytic_plan_projects_name(env)
