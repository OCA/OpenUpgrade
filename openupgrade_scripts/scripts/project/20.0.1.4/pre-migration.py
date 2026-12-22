# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from openupgradelib import openupgrade


@openupgrade.migrate()
def migrate(env, version):
    if openupgrade.column_exists(env.cr, "project_project", "stage_last_update_date"):
        openupgrade.rename_fields(
            env,
            [
                (
                    "project.project",
                    "project_project",
                    "stage_last_update_date",
                    "date_last_stage_update",
                ),
            ],
        )
