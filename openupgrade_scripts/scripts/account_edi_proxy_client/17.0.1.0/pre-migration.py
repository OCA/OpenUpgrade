# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from openupgradelib import openupgrade

# v16 users were linked to an EDI format; v17 uses a proxy type instead.
_PROXY_TYPE_BY_EDI_FORMAT = {
    "peppol": "peppol",
    "fattura_pa": "l10n_it_edi",
}


def _fill_proxy_type(env):
    openupgrade.logged_query(
        env.cr,
        """
        ALTER TABLE account_edi_proxy_client_user
        ADD COLUMN IF NOT EXISTS proxy_type VARCHAR
        """,
    )
    for edi_format_code, proxy_type in _PROXY_TYPE_BY_EDI_FORMAT.items():
        openupgrade.logged_query(
            env.cr,
            """
            UPDATE account_edi_proxy_client_user u
            SET proxy_type = %s
            FROM account_edi_format f
            WHERE f.id = u.edi_format_id AND f.code = %s
            """,
            (proxy_type, edi_format_code),
        )


def _fill_edi_mode(env):
    """In v16, the mode came from the account_edi_proxy_client.demo parameter
    (see v16 AccountEdiProxyClientUser._get_demo_state)."""
    demo_state = (
        env["ir.config_parameter"]
        .sudo()
        .get_param("account_edi_proxy_client.demo", False)
    )
    if demo_state in ("prod", False):
        edi_mode = "prod"
    elif demo_state == "test":
        edi_mode = "test"
    else:
        edi_mode = "demo"
    openupgrade.logged_query(
        env.cr,
        """
        ALTER TABLE account_edi_proxy_client_user
        ADD COLUMN IF NOT EXISTS edi_mode VARCHAR
        """,
    )
    openupgrade.logged_query(
        env.cr,
        "UPDATE account_edi_proxy_client_user SET edi_mode = %s",
        (edi_mode,),
    )


@openupgrade.migrate()
def migrate(env, version):
    _fill_proxy_type(env)
    _fill_edi_mode(env)
