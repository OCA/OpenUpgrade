# Copyright 2026 Tecnativa - Pilar Vargas
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from openupgradelib import openupgrade


def rename_legacy_custom_assets(env):
    """
    Assets customized with the website editor before 16.0 still use the
    web.assets_common bundle in their custom URL. make_scss_customization looks
    for web.assets_frontend, so without this it would add a second replace
    directive for the same file and break every page.
    """
    env.cr.execute(
        """
        UPDATE ir_asset
        SET path = replace(
                path, '/_custom/web.assets_common/', '/_custom/web.assets_frontend/'
            ),
            name = replace(name, 'web.assets_common', 'web.assets_frontend')
        WHERE path LIKE '/_custom/web.assets_common/%'
        """
    )
    env.cr.execute(
        """
        UPDATE ir_attachment
        SET url = replace(
            url, '/_custom/web.assets_common/', '/_custom/web.assets_frontend/'
        )
        WHERE url LIKE '/_custom/web.assets_common/%'
        """
    )


def preserve_footer_color_combination(env):
    for website in env["website"].search([]):
        env["website.assets"].with_context(
            website_id=website.id
        ).make_scss_customization(
            "/website/static/src/scss/options/colors/user_color_palette.scss",
            {"footer": 5},
        )


@openupgrade.migrate()
def migrate(env, version):
    rename_legacy_custom_assets(env)
    preserve_footer_color_combination(env)
    openupgrade.cow_templates_replicate_upstream(env.cr)
