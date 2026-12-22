# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from openupgradelib import openupgrade


def _map_leave_types(env):
    # The link was optional and only existed with hr_work_entry_holidays.
    cr = env.cr
    cr.execute(
        """
        ALTER TABLE hr_leave_type
            ADD COLUMN IF NOT EXISTS work_entry_type_id integer,
            ADD COLUMN IF NOT EXISTS openupgrade_type_id integer
        """
    )
    # Keep one original payroll code per shared type, preferring active types.
    openupgrade.logged_query(
        cr,
        """
        WITH linked AS (
            SELECT DISTINCT ON (w.id) l.id, w.id AS target
              FROM hr_leave_type l
              JOIN hr_work_entry_type w ON w.id = l.work_entry_type_id
             ORDER BY w.id, l.active DESC NULLS LAST, l.id
        )
        UPDATE hr_leave_type l
           SET openupgrade_type_id = linked.target
          FROM linked
         WHERE l.id = linked.id AND l.openupgrade_type_id IS NULL
        """,
    )
    # A separate target prevents different leave policies overwriting one another.
    openupgrade.logged_query(
        cr,
        """
        WITH missing AS (
            UPDATE hr_leave_type
               SET openupgrade_type_id = nextval(
                   pg_get_serial_sequence('hr_work_entry_type', 'id')
               )
             WHERE openupgrade_type_id IS NULL
         RETURNING *
        )
        INSERT INTO hr_work_entry_type
            (id, name, code, country_id, count_as, amount_rate, active,
             sequence, color, resource_calendar_selectable)
        SELECT l.openupgrade_type_id, l.name,
               CASE WHEN EXISTS (
                   SELECT FROM hr_work_entry_type
                    WHERE code = 'OU_LEAVE_' || l.openupgrade_type_id
               ) THEN 'OU_LEAVE_' || gen_random_uuid()
                 ELSE 'OU_LEAVE_' || l.openupgrade_type_id END,
               l.country_id,
               CASE WHEN l.time_type = 'other' THEN 'working_time'
                    ELSE 'absence' END,
               COALESCE(w.amount_rate, CASE WHEN l.unpaid THEN 0 ELSE 1 END),
               l.active, l.sequence, l.color, false
          FROM missing l
          LEFT JOIN hr_work_entry_type w ON w.id = l.work_entry_type_id
        """,
    )
    openupgrade.logged_query(
        cr,
        """
        UPDATE ir_model_data d
           SET model = 'hr.work.entry.type', res_id = l.openupgrade_type_id
          FROM hr_leave_type l
         WHERE d.model = 'hr.leave.type' AND d.res_id = l.id
        """,
    )


def _migrate_leave_references(env):
    for table, field in (
        ("hr_leave", "holiday_status_id"),
        ("hr_leave_allocation", "holiday_status_id"),
        ("hr_leave_accrual_plan", "time_off_type_id"),
    ):
        env.cr.execute(
            f"""
            ALTER TABLE {table}
                ADD COLUMN IF NOT EXISTS work_entry_type_id integer,
                ALTER COLUMN {field} DROP NOT NULL
            """
        )
        openupgrade.logged_query(
            env.cr,
            f"""
            UPDATE {table} t
               SET work_entry_type_id = l.openupgrade_type_id
              FROM hr_leave_type l
             WHERE t.{field} = l.id
            """,
        )
    env.cr.execute(
        "ALTER TABLE hr_leave ADD COLUMN IF NOT EXISTS request_duration varchar"
    )
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE hr_leave h
           SET request_duration = CASE
               WHEN h.request_date_from <> h.request_date_to THEN 'full'
               WHEN l.request_unit = 'hour' THEN 'specific'
               WHEN l.request_unit IN ('half_day', 'natural_day_half_day')
                    AND h.request_date_from_period = h.request_date_to_period
               THEN h.request_date_from_period
               ELSE 'full'
           END
          FROM hr_leave_type l
         WHERE h.holiday_status_id = l.id
        """,
    )


@openupgrade.migrate()
def migrate(env, version):
    _map_leave_types(env)
    _migrate_leave_references(env)
