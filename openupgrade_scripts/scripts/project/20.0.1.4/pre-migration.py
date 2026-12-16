# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from openupgradelib import openupgrade

# pylint: disable=odoo-addons-relative-import
from odoo.addons.openupgrade_scripts.duration_tracking import fill_duration_tracking

_added_columns = [
    ("project.collaborator", "access_mode", "selection", None, "project_collaborator"),
    ("project.project", "date_last_stage_update", "datetime", None, "project_project"),
]


def project_collaborator_access_mode(env):
    """
    v19 collaborators could edit all tasks of the project, including stage and
    priority: that is 'advanced_edit' in v20.

    v19 collaborators with limited_access saw and edited only the tasks they follow
    and could create tasks. v20 has no such mode: every collaborator reads all tasks
    of the project, 'edit' and 'advanced_edit' write all of them. To not widen their
    access, these collaborator records are removed (copied to a legacy table). They
    keep reading the tasks they follow, like portal followers of the project without
    collaborator record, but no longer see the project, create or edit tasks
    """
    cr = env.cr
    openupgrade.logged_query(
        cr,
        """
        UPDATE project_collaborator SET access_mode='advanced_edit'
        WHERE access_mode IS NULL AND limited_access IS NOT TRUE
        """,
    )
    cr.execute("SELECT count(*) FROM project_collaborator WHERE limited_access")
    if not cr.fetchone()[0]:
        return
    legacy_table = openupgrade.get_legacy_name("project_collaborator_limited")
    if not openupgrade.table_exists(cr, legacy_table):
        openupgrade.logged_query(
            cr,
            f"""
            CREATE TABLE {legacy_table} AS
            SELECT * FROM project_collaborator WHERE FALSE
            """,
        )
    openupgrade.logged_query(
        cr,
        f"""
        WITH removed AS (
            DELETE FROM project_collaborator WHERE limited_access RETURNING *
        )
        INSERT INTO {legacy_table} SELECT * FROM removed
        """,
    )
    openupgrade.message(
        cr,
        "project",
        "project_collaborator",
        "limited_access",
        "Collaborators with limited access removed, see table %s: v20 has no access "
        "mode restricted to followed tasks. They keep reading the tasks they follow, "
        "but no longer see the project, create or edit tasks",
        legacy_table,
    )


@openupgrade.migrate()
def migrate(env, version):
    openupgrade.add_columns(env, _added_columns)
    project_collaborator_access_mode(env)
    fill_duration_tracking(env, "project.task", "project_task")
    fill_duration_tracking(env, "project.project", "project_project")
    # new field, the default would be the migration date (rotting starts then)
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE project_project
        SET date_last_stage_update=(duration_tracking->>'d')::timestamp
        WHERE date_last_stage_update IS NULL
        """,
    )
