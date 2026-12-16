# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from openupgradelib import openupgrade


@openupgrade.migrate()
def migrate(env, version):
    # the livechat source moved from crm_livechat to utm
    openupgrade.rename_xmlids(
        env.cr, [("crm_livechat.utm_source_livechat", "utm.utm_source_livechat")]
    )
