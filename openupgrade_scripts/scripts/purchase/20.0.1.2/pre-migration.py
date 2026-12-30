# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from openupgradelib import openupgrade

_renamed_fields = [
    ("purchase.order.line", "purchase_order_line", "product_uom_id", "uom_id"),
]


# fields of a report without table: only the saved filters and export templates
_renamed_field_references = [
    ("purchase.report", "product_uom_id", "uom_id"),
]


def purchase_order_document_tax_mode(env):
    """New required field, computed from the company setting; fill it in SQL."""
    openupgrade.add_columns(
        env,
        [("purchase.order", "document_tax_mode", "selection", None, "purchase_order")],
    )
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE purchase_order po
        SET document_tax_mode = COALESCE(rc.account_price_include, 'tax_excluded')
        FROM res_company rc
        WHERE rc.id = po.company_id AND po.document_tax_mode IS NULL
        """,
    )


def purchase_order_line_price_unit_product_uom(env):
    """
    price_unit_product_uom is stored in v20: the unit price per unit of the
    product, converted like uom.uom#_compute_price (no rounding). Fill it in SQL
    instead of an ORM compute over all order lines. Sections, notes and down
    payments get 0, like the compute.
    """
    if openupgrade.column_exists(
        env.cr, "purchase_order_line", "price_unit_product_uom"
    ):
        return
    openupgrade.logged_query(
        env.cr,
        """
        ALTER TABLE purchase_order_line
        ADD COLUMN price_unit_product_uom double precision
        """,
    )
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE purchase_order_line
        SET price_unit_product_uom = CASE
            WHEN display_type IS NOT NULL OR is_downpayment THEN 0
            ELSE COALESCE(price_unit, 0)
        END
        """,
    )
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE purchase_order_line pol
        SET price_unit_product_uom =
            pol.price_unit * product_uom.factor / line_uom.factor
        FROM uom_uom line_uom, product_product pp, product_template pt,
            uom_uom product_uom
        WHERE line_uom.id = pol.uom_id
        AND pp.id = pol.product_id
        AND pt.id = pp.product_tmpl_id
        AND product_uom.id = pt.uom_id
        AND pol.display_type IS NULL
        AND pol.is_downpayment IS NOT TRUE
        AND COALESCE(pol.price_unit, 0) != 0
        AND line_uom.id != product_uom.id
        AND line_uom.factor != 0
        """,
    )


def purchase_order_line_qty_to_invoice_raw(env):
    """New stored compute (ordered minus invoiced quantity); fill it in SQL."""
    if openupgrade.column_exists(env.cr, "purchase_order_line", "qty_to_invoice_raw"):
        return
    openupgrade.logged_query(
        env.cr,
        "ALTER TABLE purchase_order_line ADD COLUMN qty_to_invoice_raw numeric",
    )
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE purchase_order_line
        SET qty_to_invoice_raw = COALESCE(product_qty, 0) - COALESCE(qty_invoiced, 0)
        """,
    )


def purchase_order_line_non_deductible_tax(env):
    """
    New stored amount of the non deductible taxes of a line, computed together
    with the line amounts. Start with 0; the post-migration computes the lines
    with a non deductible tax, so the ORM doesn't recompute all order lines.
    """
    if openupgrade.column_exists(env.cr, "purchase_order_line", "non_deductible_tax"):
        return
    openupgrade.logged_query(
        env.cr,
        """
        ALTER TABLE purchase_order_line
        ADD COLUMN non_deductible_tax double precision DEFAULT 0;
        ALTER TABLE purchase_order_line
        ALTER COLUMN non_deductible_tax DROP DEFAULT;
        """,
    )


@openupgrade.migrate()
def migrate(env, version):
    openupgrade.rename_fields(env, _renamed_fields)
    openupgrade.rename_field_references(env, _renamed_field_references)
    purchase_order_document_tax_mode(env)
    purchase_order_line_price_unit_product_uom(env)
    purchase_order_line_qty_to_invoice_raw(env)
    purchase_order_line_non_deductible_tax(env)
