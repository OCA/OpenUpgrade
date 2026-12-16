# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from openupgradelib import openupgrade

from odoo.tools import is_html_empty


def mailing_mailing_mailing_filter_ids(env):
    """
    mailing_filter_id (many2one) -> mailing_filter_ids (many2many). v19 copied the
    domain of the filter once, v20 computes the domain from the filters: link only
    mailings whose domain is still the one of their filter, so that a later change
    of the filter doesn't overwrite a domain changed by hand
    """
    openupgrade.logged_query(
        env.cr,
        """
        INSERT INTO mail_mass_mailing_filter_rel (mailing_mailing_id, mailing_filter_id)
        SELECT mailing.id, mailing.mailing_filter_id
        FROM mailing_mailing mailing
        JOIN mailing_filter ON mailing_filter.id=mailing.mailing_filter_id
        WHERE mailing.mailing_domain=mailing_filter.mailing_domain
        ON CONFLICT DO NOTHING
        """,
    )


def mailing_mailing_favorite(env):
    """
    v19 favorites were offered as templates for new mailings, v20 has separate
    template mailings: save each favorite email mailing as template, like the v20
    action does
    """
    cr = env.cr
    cr.execute(
        """
        SELECT id FROM mailing_mailing
        WHERE favorite AND mailing_type='mail' AND NOT COALESCE(is_template, FALSE)
        ORDER BY id
        """
    )
    Mailing = env["mailing.mailing"].with_context(active_test=False)
    for mailing in Mailing.browse([row[0] for row in cr.fetchall()]):
        if is_html_empty(mailing.body_arch) or Mailing.search_count(
            [
                ("is_template", "=", True),
                ("subject", "=", mailing.subject),
                ("body_arch", "=", mailing.body_arch),
            ]
        ):
            continue
        mailing.sudo().action_save_as_template()


def mailing_contact_last_datetimes(env):
    """
    v20 stores on the mailing contact when it last opened, clicked or replied to a
    mailing (an open is implied by a click or a reply): fill them from the traces
    """
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE mailing_contact
        SET last_opened_datetime=GREATEST(trace.opened, trace.clicked, trace.replied),
            last_clicked_datetime=trace.clicked,
            last_replied_datetime=trace.replied
        FROM (
            SELECT res_id, MAX(open_datetime) AS opened,
                MAX(links_click_datetime) AS clicked, MAX(reply_datetime) AS replied
            FROM mailing_trace
            WHERE model='mailing.contact' AND res_id IS NOT NULL
            GROUP BY res_id
        ) trace
        WHERE mailing_contact.id=trace.res_id
        AND COALESCE(trace.opened, trace.clicked, trace.replied) IS NOT NULL
        """,
    )


@openupgrade.migrate()
def migrate(env, version):
    openupgrade.load_data(env, "mass_mailing", "20.0.2.7/noupdate_changes.xml")
    mailing_mailing_mailing_filter_ids(env)
    mailing_mailing_favorite(env)
    mailing_contact_last_datetimes(env)
