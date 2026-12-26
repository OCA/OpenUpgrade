# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from openupgradelib import openupgrade

renamed_fields = [
    ("res.partner", "res_partner", "peppol_eas", "routing_scheme"),
    ("res.partner", "res_partner", "peppol_endpoint", "routing_endpoint"),
]


def res_partner_routing_scheme(env):
    """
    v19 filled the scheme of every partner with a country, also without endpoint. v20
    sets both or none
    """
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE res_partner SET routing_scheme = NULL, routing_endpoint = NULL
        WHERE COALESCE(routing_scheme, '') = '' AND routing_endpoint IS NOT NULL
        OR COALESCE(routing_endpoint, '') = '' AND routing_scheme IS NOT NULL
        """,
    )


@openupgrade.migrate()
def migrate(env, version):
    # The fields are computed and editable in both versions. Without the rename, v20
    # computes them again from the VAT number, and electronic invoices of partners with
    # an identifier entered by hand go to another address, or nowhere
    openupgrade.rename_fields(env, renamed_fields)
    res_partner_routing_scheme(env)
