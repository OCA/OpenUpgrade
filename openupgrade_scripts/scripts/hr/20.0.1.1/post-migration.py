# Copyright 2026 Tecnativa - Víctor Martínez
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from collections import defaultdict

from openupgradelib import openupgrade


def _hr_employee_calendar_planning(env):
    """Migrate employee calendar planning lines to employee versions.

    Each legacy planning line defines the working calendar to be used during its
    validity period. Create or reuse an employee version at the beginning of each
    period and update the calendar of all existing versions within that period.

    This also ensures that versions created for other employee changes (e.g. job
    position or salary changes) retain the calendar defined by the corresponding
    planning line.
    """
    if not openupgrade.table_exists(env.cr, "hr_employee_calendar"):
        return
    env.cr.execute(
        """
        SELECT
            hec.employee_id,
            hec.date_start,
            hec.date_end,
            hec.calendar_id
        FROM hr_employee_calendar AS hec
        ORDER BY
            hec.employee_id ASC,
            hec.date_start ASC NULLS FIRST,
            hec.id ASC
        """
    )
    # Group planning lines by employee to avoid repeatedly searching for the same
    # employee while processing its calendar planning.
    lines_by_employee = defaultdict(list)
    for row in env.cr.dictfetchall():
        lines_by_employee[row["employee_id"]].append(row)
    # Disable tracking because these changes are part of the migration, not regular
    # user-initiated modifications.
    employee_model = env["hr.employee"].with_context(tracking_disable=True)
    version_model = env["hr.version"].with_context(
        tracking_disable=True, active_test=False
    )
    for employee_id, lines in lines_by_employee.items():
        employee = employee_model.browse(employee_id)
        for line in lines:
            # When date_start is not set, the planning line applies from the employee
            # creation date.
            date_start = line["date_start"] or employee.create_date.date()
            # create_version() returns the existing version if one already has this
            # date_version; otherwise, it creates a new version based on the employee's
            # existing data.
            version = employee.create_version({"date_version": date_start})
            calendar_id = line["calendar_id"]
            date_end = line["date_end"]
            # Retrieve all versions whose effective start date falls within the
            # planning period. This includes intermediate versions created for other
            # employee changes, ensuring that the planned calendar is preserved
            # throughout the entire period.
            domain = [
                ("employee_id", "=", employee.id),
                ("date_version", ">=", date_start),
            ]
            # date_end is inclusive. When it is not defined, the planning line applies
            # to all subsequent versions.
            if date_end:
                domain.append(("date_version", "<=", date_end))
            versions = version_model.search(domain)
            # Ensure the version created or retrieved at date_start is included in the
            # versions to update.
            versions |= version
            # Avoid unnecessary writes when the version already uses the calendar
            # specified by the planning line.
            versions_to_change = versions.filtered(
                lambda x, calendar_id=calendar_id: (
                    x.resource_calendar_id.id != calendar_id
                )
            )
            if versions_to_change:
                versions_to_change.write({"resource_calendar_id": calendar_id})


@openupgrade.migrate()
def migrate(env, version):
    _hr_employee_calendar_planning(env)
