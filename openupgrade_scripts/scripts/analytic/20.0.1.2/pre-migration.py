# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from openupgradelib import openupgrade


def account_analytic_distribution_model(env):
    """
    analytic_distribution is required in v20. A distribution model without
    distribution applies nothing, remove it
    """
    openupgrade.logged_query(
        env.cr,
        """
        DELETE FROM account_analytic_distribution_model
        WHERE analytic_distribution IS NULL
        OR analytic_distribution='{}'::jsonb
        """,
    )


@openupgrade.migrate()
def migrate(env, version):
    account_analytic_distribution_model(env)
