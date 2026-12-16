# Copyright 2026 ForgeFlow S.L. (https://www.forgeflow.com)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from openupgradelib import openupgrade


def _remove_obsolete_website_views(env):
    # Remove website-specific copies to prevent conflicts during
    # the standard cleanup of obsolete views.
    website_keys = [
        "website_livechat.channel_list_page",
        "website_livechat.channel_page",
    ]
    env["ir.ui.view"].with_context(active_test=False).search(
        [("key", "in", website_keys), ("website_id", "!=", False)]
    ).unlink()


@openupgrade.migrate()
def migrate(env, version):
    openupgrade.delete_records_safely_by_xml_id(
        env,
        [
            "website_livechat.im_livechat_channel_rule_public",
        ],
    )
    _remove_obsolete_website_views(env)
