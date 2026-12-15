# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from openupgradelib import openupgrade

renamed_fields = [
    (
        "pos.config",
        "pos_config",
        "auto_validate_terminal_payment",
        "auto_validate_electronic_payment",
    ),
    (
        "pos.config",
        "pos_config",
        "is_closing_entry_by_product",
        "use_closing_entry_by_product",
    ),
    ("pos.config", "pos_config", "is_header_or_footer", "use_header_or_footer"),
    ("pos.config", "pos_config", "is_order_printer", "use_order_printer"),
    ("pos.config", "pos_config", "printer_ids", "preparation_printer_ids"),
    (
        "pos.payment.method",
        "pos_payment_method",
        "use_payment_terminal",
        "payment_provider",
    ),
    ("pos.printer", "pos_printer", "epson_printer_ip", "printer_ip"),
]


def pos_payment_method_type(env):
    """
    pos.payment.method#type was computed and not stored in v19, now it's a required
    field. Use the v19 computation
    """
    openupgrade.add_columns(
        env,
        [("pos.payment.method", "type", "selection", None, "pos_payment_method")],
    )
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE pos_payment_method pm
        SET type=COALESCE(
            (
                SELECT aj.type FROM account_journal aj
                WHERE aj.id=pm.journal_id AND aj.type IN ('cash', 'bank')
            ),
            'pay_later'
        )
        WHERE pm.type IS NULL
        """,
    )


def pos_payment_method_company_id(env):
    """
    pos.payment.method#company_id is required now
    """
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE pos_payment_method pm
        SET company_id=aj.company_id
        FROM account_journal aj
        WHERE pm.company_id IS NULL AND aj.id=pm.journal_id
        """,
    )


def pos_payment_method_custom_image(env):
    """
    The image uploaded by the user is pos.payment.method#custom_image now, #image is
    computed from it or from the payment provider
    """
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE ir_attachment
        SET res_field='custom_image'
        WHERE res_model='pos.payment.method' AND res_field='image'
        """,
    )


def pos_config_journal_id(env):
    """
    pos.config#journal_id is the journal for invoices now, which was #invoice_journal_id
    in v19. Use SQL so that pos.order#sale_journal keeps its value
    """
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE pos_config pc
        SET journal_id=pc.invoice_journal_id
        FROM account_journal aj
        WHERE
            aj.id=pc.invoice_journal_id
            AND aj.type='sale'
            AND pc.journal_id IS DISTINCT FROM pc.invoice_journal_id
        """,
    )


def pos_config_session_closing_mode(env):
    """
    The default for new configurations is to post the accounting entries daily, keep
    the v19 behaviour of posting them when closing the session
    """
    openupgrade.add_columns(
        env,
        [("pos.config", "session_closing_mode", "selection", "closing", "pos_config")],
    )


def default_session_closing_partner(env):
    """
    Create the partner of point_of_sale_data.xml before pos.config#default_partner_id
    is filled: if it doesn't exist, the field's default creates a partner of its own,
    restricted to the current company
    """
    if env.ref(
        "point_of_sale.default_session_closing_partner", raise_if_not_found=False
    ):
        return
    partner = env["res.partner"].create(
        {"name": "Odoo POS", "active": False, "is_company": False}
    )
    openupgrade.add_xmlid(
        env.cr,
        "point_of_sale",
        "default_session_closing_partner",
        "res.partner",
        partner.id,
        noupdate=True,
    )


def pos_bill_name(env):
    """
    pos.bill#name is required now
    """
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE pos_bill
        SET name=trim_scale(value)::varchar
        WHERE name IS NULL
        """,
    )


@openupgrade.migrate()
def migrate(env, version):
    openupgrade.rename_fields(env, renamed_fields)
    pos_payment_method_type(env)
    pos_payment_method_company_id(env)
    pos_payment_method_custom_image(env)
    pos_config_journal_id(env)
    pos_config_session_closing_mode(env)
    default_session_closing_partner(env)
    pos_bill_name(env)
