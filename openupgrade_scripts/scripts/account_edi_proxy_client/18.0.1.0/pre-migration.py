# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from openupgradelib import openupgrade


def _private_key_to_certificate_key(env):
    """The binary private_key field is replaced by private_key_id, a
    certificate.key record. Without the key, the user can no longer talk to the
    proxy and the registration (e.g. Peppol) is lost."""
    if not openupgrade.column_exists(
        env.cr, "account_edi_proxy_client_user", "private_key"
    ):
        return
    openupgrade.logged_query(
        env.cr,
        """
        ALTER TABLE account_edi_proxy_client_user
        ADD COLUMN IF NOT EXISTS private_key_id INTEGER
        """,
    )
    env.cr.execute(
        """
        SELECT id, company_id, private_key, edi_identification
        FROM account_edi_proxy_client_user
        WHERE private_key IS NOT NULL AND private_key_id IS NULL
        """
    )
    for user_id, company_id, private_key, edi_identification in env.cr.fetchall():
        # private_key holds the base64 encoded PEM, as certificate.key content
        key = (
            env["certificate.key"]
            .sudo()
            .create(
                {
                    "name": f"{edi_identification} EDI proxy private key",
                    "content": bytes(private_key),
                    "company_id": company_id,
                }
            )
        )
        openupgrade.logged_query(
            env.cr,
            """
            UPDATE account_edi_proxy_client_user
            SET private_key_id = %s
            WHERE id = %s
            """,
            (key.id, user_id),
        )


@openupgrade.migrate()
def migrate(env, version):
    _private_key_to_certificate_key(env)
