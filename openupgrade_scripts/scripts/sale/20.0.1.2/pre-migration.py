# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from openupgradelib import openupgrade
from psycopg2 import sql

from odoo import SUPERUSER_ID

# In v20 this xmlid is an ir.actions.server instead of an ir.actions.act_window.
# Loading the new record over the old one fails with "found record of
# different model", so the old window action has to go first.
_xmlids_model_changed = ["sale.action_accrued_revenue_entry_sale_order_line"]


def delete_window_actions(env, xmlids):
    """
    Delete the v19 window action behind each xmlid. Only act while the xmlid
    still points to an ir.actions.act_window, so a second run leaves the new
    server action alone; a dangling xmlid is dropped as well.
    """
    for xmlid in xmlids:
        module, name = xmlid.split(".")
        env.cr.execute(
            """
            SELECT id, res_id FROM ir_model_data
            WHERE module = %s AND name = %s AND model = 'ir.actions.act_window'
            """,
            (module, name),
        )
        row = env.cr.fetchone()
        if not row:
            continue
        imd_id, res_id = row
        env["ir.actions.act_window"].browse(res_id).exists().unlink()
        openupgrade.logged_query(
            env.cr, "DELETE FROM ir_model_data WHERE id = %s", (imd_id,)
        )


def product_template_sale_delay(env):
    """
    product.template#sale_delay moved from stock to sale and is company
    dependent in v20. Odoo cannot cast the integer column to jsonb, so build
    the jsonb value here: the old value for every existing company that can
    use the product, i.e. all companies for shared products, otherwise the
    product's company and its branches. As Odoo does on write, a value equal
    to the company's fallback (the ir.default of the field, else 0) is not
    stored. Companies created after the migration read the fallback, as
    company dependent fields have no per-record fallback.
    """
    env.cr.execute(
        """
        SELECT data_type FROM information_schema.columns
        WHERE table_schema = current_schema()
        AND table_name = 'product_template' AND column_name = 'sale_delay'
        """
    )
    row = env.cr.fetchone()
    if not row or row[0] == "jsonb":
        return
    legacy = openupgrade.get_legacy_name("sale_delay")
    openupgrade.rename_columns(env.cr, {"product_template": [("sale_delay", legacy)]})
    openupgrade.logged_query(
        env.cr, "ALTER TABLE product_template ADD COLUMN sale_delay jsonb"
    )
    openupgrade.logged_query(
        env.cr,
        sql.SQL(
            """
            WITH fallback AS (
                SELECT rc.id AS company_id, COALESCE((
                    SELECT (d.json_value::jsonb #>> '{{}}')::numeric::integer
                    FROM ir_default d
                    JOIN ir_model_fields imf ON imf.id = d.field_id
                    WHERE imf.model = 'product.template'
                        AND imf.name = 'sale_delay'
                        AND (d.user_id IS NULL OR d.user_id = %(superuser)s)
                        AND (d.company_id IS NULL OR d.company_id = rc.id)
                        AND d.condition IS NULL
                        AND jsonb_typeof(d.json_value::jsonb) = 'number'
                    ORDER BY d.user_id NULLS LAST, d.company_id NULLS LAST, d.id
                    LIMIT 1
                ), 0) AS value
                FROM res_company rc
            )
            UPDATE product_template pt
            SET sale_delay = (
                SELECT jsonb_object_agg(rc.id::text, COALESCE(pt.{legacy}, 0))
                FROM res_company rc
                JOIN fallback f ON f.company_id = rc.id
                LEFT JOIN res_company pc ON pc.id = pt.company_id
                WHERE (
                    pt.company_id IS NULL
                    OR rc.parent_path LIKE pc.parent_path || '%%'
                )
                AND COALESCE(pt.{legacy}, 0) <> f.value
            )
            WHERE COALESCE(pt.{legacy}, 0) <> 0
                OR EXISTS (SELECT 1 FROM fallback WHERE value <> 0)
            """
        ).format(legacy=sql.Identifier(legacy)),
        {"superuser": SUPERUSER_ID},
    )


def product_template_reinvoice_policy(env):
    """expense_policy is renamed to reinvoice_policy (same values)."""
    if openupgrade.column_exists(env.cr, "product_template", "expense_policy"):
        openupgrade.rename_fields(
            env,
            [
                (
                    "product.template",
                    "product_template",
                    "expense_policy",
                    "reinvoice_policy",
                )
            ],
        )


def product_template_invoice_policy(env):
    """
    invoice_policy becomes required. Give empty values the v19 default: the
    ir.default of the product's company, the global one, else 'order'.
    """
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE product_template pt
        SET invoice_policy = COALESCE(
            (
                SELECT d.json_value::jsonb #>> '{}'
                FROM ir_default d
                JOIN ir_model_fields imf ON imf.id = d.field_id
                WHERE imf.model = 'product.template'
                    AND imf.name = 'invoice_policy'
                    AND d.user_id IS NULL
                    AND d.condition IS NULL
                    AND (d.company_id = pt.company_id OR d.company_id IS NULL)
                    AND d.json_value::jsonb #>> '{}' IN ('order', 'delivery')
                ORDER BY d.company_id IS NULL, d.id
                LIMIT 1
            ),
            'order'
        )
        WHERE pt.invoice_policy IS NULL
        """,
    )


def sale_order_prepayment_percent(env):
    """
    require_payment is gone; v20 asks for a payment when prepayment_percent is
    positive. v19 filled prepayment_percent from the company also for orders
    without online payment, so these would suddenly ask for one.
    """
    if not openupgrade.column_exists(env.cr, "sale_order", "require_payment"):
        return
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE sale_order
        SET prepayment_percent = 0
        WHERE require_payment IS NOT TRUE
            AND COALESCE(prepayment_percent, 0) != 0
        """,
    )


def sale_order_document_tax_mode(env):
    """New required field, computed from the company setting; fill it in SQL."""
    openupgrade.add_columns(
        env, [("sale.order", "document_tax_mode", "selection", None, "sale_order")]
    )
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE sale_order so
        SET document_tax_mode = COALESCE(rc.account_price_include, 'tax_excluded')
        FROM res_company rc
        WHERE rc.id = so.company_id AND so.document_tax_mode IS NULL
        """,
    )


def sale_order_line_section_fields(env):
    """
    New stored fields of section lines (quantity 1, unit 'Units'). Fill them in
    SQL instead of an ORM compute over all order lines.
    """
    openupgrade.add_columns(
        env,
        [
            ("sale.order.line", "section_qty", "float", None, "sale_order_line"),
            ("sale.order.line", "section_uom_id", "many2one", None, "sale_order_line"),
        ],
    )
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE sale_order_line sol
        SET section_qty = 1.0,
            section_uom_id = (
                SELECT res_id FROM ir_model_data
                WHERE module = 'uom' AND name = 'product_uom_unit'
            )
        WHERE sol.display_type IN ('line_section', 'line_subsection')
            AND sol.section_qty IS NULL
        """,
    )


def account_analytic_line_reinvoice_move_id(env):
    """
    The invoice of a timesheet (sale_timesheet's timesheet_invoice_id) is
    reinvoice_move_id of sale in v20. Without it, invoiced timesheets would be
    invoiced again.
    """
    if not openupgrade.column_exists(
        env.cr, "account_analytic_line", "timesheet_invoice_id"
    ):
        return
    openupgrade.add_columns(
        env,
        [
            (
                "account.analytic.line",
                "reinvoice_move_id",
                "many2one",
                None,
                "account_analytic_line",
            )
        ],
    )
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE account_analytic_line
        SET reinvoice_move_id = timesheet_invoice_id
        WHERE timesheet_invoice_id IS NOT NULL AND reinvoice_move_id IS NULL
        """,
    )


@openupgrade.migrate()
def migrate(env, version):
    account_analytic_line_reinvoice_move_id(env)
    delete_window_actions(env, _xmlids_model_changed)
    product_template_sale_delay(env)
    product_template_reinvoice_policy(env)
    product_template_invoice_policy(env)
    sale_order_prepayment_percent(env)
    sale_order_document_tax_mode(env)
    sale_order_line_section_fields(env)
