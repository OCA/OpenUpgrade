# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from openupgradelib import openupgrade


def _migrate_sponsor_mobile(env):
    """The mobile field of event.sponsor is gone: keep its value in phone,
    as is done for res.partner and crm.lead."""
    openupgrade.copy_columns(env.cr, {"event_sponsor": [("phone", None, None)]})
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE event_sponsor
        SET phone = CONCAT(
            COALESCE(phone, ''),
            CASE WHEN COALESCE(phone, '') != '' THEN ' // ' ELSE '' END,
            mobile
        )
        WHERE COALESCE(mobile, '') != ''
        AND COALESCE(phone, '') != COALESCE(mobile, '')
        """,
    )


@openupgrade.migrate()
def migrate(env, version):
    _migrate_sponsor_mobile(env)
