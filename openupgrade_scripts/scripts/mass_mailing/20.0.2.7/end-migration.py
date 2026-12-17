# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from openupgradelib import openupgrade
from psycopg2 import sql


def utm_reference_from_mailings(env):
    """
    v19 linked the documents a mailing generated (leads, orders, invoices, link
    trackers, ...) to it through its own source (utm.source.mixin), v20 through
    utm_reference. Fill it for link trackers of a mailing and for documents of a
    source that belongs to exactly one mailing (templates, e.g. the ones made
    from v19 favorites, don't count). Done at the end, when the columns
    of all models using utm.mixin exist
    """
    cr = env.cr
    openupgrade.logged_query(
        cr,
        """
        UPDATE link_tracker
        SET utm_reference='mailing.mailing,' || mass_mailing_id
        WHERE mass_mailing_id IS NOT NULL AND utm_reference IS NULL
        """,
    )
    cr.execute(
        """
        SELECT DISTINCT model FROM ir_model_fields
        WHERE name='utm_reference' AND store AND model!='mailing.mailing'
        """
    )
    for (model,) in cr.fetchall():
        table = (
            env[model]._table if model in env else openupgrade.get_model2table(model)
        )
        if not (
            openupgrade.table_exists(cr, table)
            and openupgrade.column_exists(cr, table, "utm_reference")
            and openupgrade.column_exists(cr, table, "source_id")
        ):
            continue
        openupgrade.logged_query(
            cr,
            sql.SQL(
                """
                UPDATE {table} document
                SET utm_reference='mailing.mailing,' || mailing.id
                FROM mailing_mailing mailing
                WHERE document.source_id=mailing.source_id
                AND document.utm_reference IS NULL
                AND NOT COALESCE(mailing.is_template, FALSE)
                AND mailing.source_id IN (
                    SELECT source_id FROM mailing_mailing
                    WHERE source_id IS NOT NULL
                    AND NOT COALESCE(is_template, FALSE)
                    GROUP BY source_id HAVING COUNT(*)=1
                )
                """
            ).format(table=sql.Identifier(table)),
        )


@openupgrade.migrate()
def migrate(env, version):
    utm_reference_from_mailings(env)
