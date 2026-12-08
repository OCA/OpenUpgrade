# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from openupgradelib import openupgrade


def _migrate_booth_registration_sponsor_mobile(env):
    """The sponsor_mobile field of event.booth.registration is gone: keep its
    value in sponsor_phone, as is done for event.sponsor."""
    openupgrade.copy_columns(
        env.cr, {"event_booth_registration": [("sponsor_phone", None, None)]}
    )
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE event_booth_registration
        SET sponsor_phone = CONCAT(
            COALESCE(sponsor_phone, ''),
            CASE WHEN COALESCE(sponsor_phone, '') != '' THEN ' // ' ELSE '' END,
            sponsor_mobile
        )
        WHERE COALESCE(sponsor_mobile, '') != ''
        AND COALESCE(sponsor_phone, '') != COALESCE(sponsor_mobile, '')
        """,
    )


@openupgrade.migrate()
def migrate(env, version):
    _migrate_booth_registration_sponsor_mobile(env)
