# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""
v20 stores mail.tracking.duration.mixin#duration_tracking, which was computed from
the tracking values in v19. The v20 compute only starts counting at the migration:
{"s": <current value id>, "d": <date the current value was set>, "<value id>":
<minutes spent in that value before>}. Fill it from the tracking history instead, in
SQL, before the ORM creates the column. Candidate for openupgradelib.
"""

from openupgradelib import openupgrade
from psycopg2 import sql


def fill_duration_tracking(env, model, table, field="stage_id"):
    cr = env.cr
    if not openupgrade.column_exists(cr, table, "duration_tracking"):
        openupgrade.logged_query(
            cr,
            sql.SQL("ALTER TABLE {} ADD COLUMN duration_tracking JSONB").format(
                sql.Identifier(table)
            ),
        )
    cr.execute(
        "SELECT id FROM ir_model_fields WHERE model=%s AND name=%s", (model, field)
    )
    row = cr.fetchone()
    field_id = row and row[0] or 0
    openupgrade.logged_query(
        cr,
        sql.SQL(
            """
            WITH tracking AS (
                SELECT
                    mail_message.res_id,
                    mail_tracking_value.id,
                    mail_tracking_value.create_date,
                    COALESCE(mail_tracking_value.old_value_integer, 0) AS value_id
                FROM mail_tracking_value
                JOIN mail_message
                    ON mail_message.id=mail_tracking_value.mail_message_id
                WHERE mail_tracking_value.field_id=%(field_id)s
                AND mail_message.model=%(model)s
            ),
            segment AS (
                SELECT
                    tracking.res_id,
                    tracking.id,
                    tracking.create_date,
                    tracking.value_id,
                    EXTRACT(EPOCH FROM tracking.create_date - COALESCE(
                        lag(tracking.create_date) OVER (
                            PARTITION BY tracking.res_id ORDER BY tracking.id
                        ),
                        record.create_date,
                        tracking.create_date
                    )) AS seconds
                FROM tracking
                JOIN {table} record ON record.id=tracking.res_id
            ),
            durations AS (
                SELECT res_id, jsonb_object_agg(value_id::text, minutes) AS minutes
                FROM (
                    SELECT res_id, value_id, GREATEST(floor(sum(seconds) / 60), 0)::int
                        AS minutes
                    FROM segment
                    GROUP BY res_id, value_id
                ) per_value
                GROUP BY res_id
            ),
            last_change AS (
                SELECT DISTINCT ON (res_id) res_id, create_date
                FROM tracking
                ORDER BY res_id, id DESC
            )
            UPDATE {table} record
            SET duration_tracking=COALESCE(durations.minutes, '{{}}'::jsonb)
                || jsonb_build_object(
                    's', COALESCE(record.{field}, 0),
                    'd', to_char(
                        COALESCE(last_change.create_date, record.create_date, now()),
                        'YYYY-MM-DD HH24:MI:SS'
                    )
                )
            FROM {table} source
            LEFT JOIN durations ON durations.res_id=source.id
            LEFT JOIN last_change ON last_change.res_id=source.id
            WHERE source.id=record.id AND record.duration_tracking IS NULL
            """
        ).format(table=sql.Identifier(table), field=sql.Identifier(field)),
        {"field_id": field_id, "model": model},
    )
