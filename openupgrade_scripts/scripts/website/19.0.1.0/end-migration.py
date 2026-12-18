# Copyright 2026 Tecnativa - Pilar Vargas
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from openupgradelib import openupgrade


def preserve_footer_color_combination(env):
    url = "/website/static/src/scss/options/colors/user_color_palette.scss"
    for website in env["website"].search([("theme_id", "=", False)]):
        assets = env["website.assets"].with_context(website_id=website.id)
        custom_url = assets._make_custom_asset_url(url, "web.assets_frontend")
        content = assets._get_content_from_url(custom_url)
        if content and b"'footer':" in content:
            continue
        assets.make_scss_customization(url, {"footer": 5})


@openupgrade.migrate()
def migrate(env, version):
    preserve_footer_color_combination(env)
    openupgrade.cow_templates_replicate_upstream(env.cr)
