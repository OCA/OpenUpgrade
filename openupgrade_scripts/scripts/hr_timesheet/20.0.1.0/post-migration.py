# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from openupgradelib import openupgrade

from odoo.addons.project import _check_exists_collaborators_for_project_sharing


def project_task_remaining_hours(env):
    """
    The stored remaining hours of tasks without allocated time are 0 in v19
    (addons/hr_timesheet/models/project_task.py:146-151 @19.0). v20 subtracts the
    time spent when the parent task, or the project of a task without parent, has
    allocated time (addons/hr_timesheet/models/project_task.py:161-167 @20.0).
    Apply the v20 rule to the existing tasks
    """
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE project_task task
        SET remaining_hours = -(
            COALESCE(task.effective_hours, 0)
            + COALESCE(task.subtask_effective_hours, 0)
        )
        WHERE COALESCE(task.allocated_hours, 0) = 0
        AND COALESCE(
            CASE WHEN task.parent_id IS NOT NULL THEN (
                SELECT parent.allocated_hours FROM project_task parent
                WHERE parent.id = task.parent_id
            ) ELSE (
                SELECT project.allocated_hours FROM project_project project
                WHERE project.id = task.project_id
            ) END,
            0
        ) > 0
        AND COALESCE(task.remaining_hours, 0) != -(
            COALESCE(task.effective_hours, 0)
            + COALESCE(task.subtask_effective_hours, 0)
        )
        """,
    )


@openupgrade.migrate()
def migrate(env, version):
    # among others deactivates project.account_analytic_line_rule_manager, which
    # project creates active (a new install of hr_timesheet does the same)
    openupgrade.load_data(env, "hr_timesheet", "20.0.1.0/noupdate_changes.xml")
    openupgrade.delete_record_translations(
        env.cr,
        "hr_timesheet",
        [
            "group_hr_timesheet_approver",
            "group_hr_timesheet_user",
            "group_timesheet_manager",
        ],
        ["comment"],
    )
    # the timesheet portal rule follows the project sharing rules
    _check_exists_collaborators_for_project_sharing(env)
    project_task_remaining_hours(env)
