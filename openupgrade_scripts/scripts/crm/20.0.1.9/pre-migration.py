# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from openupgradelib import openupgrade

# pylint: disable=odoo-addons-relative-import
from odoo.addons.openupgrade_scripts.duration_tracking import fill_duration_tracking

_copied_columns = {
    "crm_team_member": [
        ("assignment_max", None, None),
    ],
}


def crm_team_member_assignment_optout(env):
    """
    assignment_optout is gone, v20 derives 'opt-out' from assignment_max=0. The
    previous capacity of opted out members stays in the legacy column
    """
    if not openupgrade.column_exists(
        env.cr, "crm_team_member", openupgrade.get_legacy_name("assignment_max")
    ):
        openupgrade.copy_columns(env.cr, _copied_columns)
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE crm_team_member SET assignment_max=0
        WHERE assignment_optout AND assignment_max IS DISTINCT FROM 0
        """,
    )


@openupgrade.migrate()
def migrate(env, version):
    crm_team_member_assignment_optout(env)
    fill_duration_tracking(env, "crm.lead", "crm_lead")
