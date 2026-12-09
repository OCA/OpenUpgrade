# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from openupgradelib import openupgrade


def pos_journals_type_sale(env):
    """
    When closing a session, v20 searches the journal with code POSS and type sale, and
    creates it if it doesn't find one, which fails because of the unique code per
    company. v19 created POSS with type general, so convert it
    """
    journals = (
        env["account.journal"]
        .with_context(active_test=False)
        .search([("code", "=", "POSS"), ("type", "=", "general")])
    )
    for journal in journals:
        vals = {"type": "sale"}
        if not journal.default_account_id:
            categories = env["product.category"].with_company(journal.company_id)
            account = categories._fields[
                "property_account_income_categ_id"
            ].get_company_dependent_fallback(categories)
            if account:
                vals["default_account_id"] = account.id
        journal.write(vals)


def pos_session_sale_move_ids(env):
    """
    v19 pos.session#move_id is account.move#pos_session_sales_id now
    """
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE account_move am
        SET pos_session_sales_id=ps.id
        FROM pos_session ps
        WHERE
            am.id=ps.move_id
            AND am.pos_session_sales_id IS NULL
            AND am.pos_session_refunds_id IS NULL
            AND am.pos_session_correction_id IS NULL
        """,
    )


def pos_config_preparation_devices(env):
    """
    Show the preparation printers in the settings of configurations using them
    """
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE pos_config
        SET preparation_devices=TRUE
        WHERE use_order_printer
        """,
    )


def pos_config_receipt_printers(env):
    """
    The Epson receipt printer of a v19 configuration is a pos.printer of type receipt
    now, with the cash drawer setting
    """
    env.cr.execute(
        """
        SELECT id, epson_printer_ip, COALESCE(iface_cashdrawer, FALSE)
        FROM pos_config
        WHERE other_devices AND COALESCE(epson_printer_ip, '') != ''
        ORDER BY id
        """
    )
    printers = {}
    for config_id, printer_ip, use_cashdrawer in env.cr.fetchall():
        key = (printer_ip, use_cashdrawer)
        if key not in printers:
            printers[key] = env["pos.printer"].create(
                {
                    "name": printer_ip,
                    "printer_type": "epson_epos",
                    "use_type": "receipt",
                    "printer_ip": printer_ip,
                    "use_cashdrawer": use_cashdrawer,
                }
            )
        printers[key].pos_config_ids = [(4, config_id)]


def pos_payment_currency_rate(env):
    """
    pos.payment#currency_rate was related to the order's rate, now it's stored
    """
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE pos_payment pp
        SET currency_rate=po.currency_rate
        FROM pos_order po
        WHERE po.id=pp.pos_order_id AND pp.currency_rate IS NULL
        """,
    )


@openupgrade.migrate()
def migrate(env, version):
    openupgrade.load_data(env, "point_of_sale", "20.0.1.0.2/noupdate_changes.xml")
    pos_journals_type_sale(env)
    pos_session_sale_move_ids(env)
    pos_config_preparation_devices(env)
    pos_config_receipt_printers(env)
    pos_payment_currency_rate(env)
