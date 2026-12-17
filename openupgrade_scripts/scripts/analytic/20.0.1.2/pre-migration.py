# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from openupgradelib import openupgrade


def account_analytic_distribution_model(env):
    """
    analytic_distribution is required in v20
    (addons/analytic/models/analytic_distribution_model.py:18 @20.0). A model without
    distribution applies nothing, with NULL as with an empty distribution
    (_get_distribution skips it, :70-71 @20.0): set NULL to an empty distribution
    and keep the records
    """
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE account_analytic_distribution_model
        SET analytic_distribution='{}'::jsonb
        WHERE analytic_distribution IS NULL
        """,
    )


@openupgrade.migrate()
def migrate(env, version):
    account_analytic_distribution_model(env)
