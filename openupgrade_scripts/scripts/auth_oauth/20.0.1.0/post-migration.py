# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from openupgradelib import openupgrade


@openupgrade.migrate()
def migrate(env, version):
    # v20 no longer loads Font Awesome: providers with the v19 default CSS class
    # get the v20 default. The shipped providers set their own class
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE auth_oauth_provider
        SET css_class='oi oi-fw text-primary'
        WHERE css_class='fa fa-fw fa-sign-in text-primary'
        """,
    )
