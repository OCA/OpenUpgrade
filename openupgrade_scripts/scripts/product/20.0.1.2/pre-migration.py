# Copyright 2026 Hunki Enterprises BV
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import json

from openupgradelib import openupgrade, openupgrade_tools

_renamed_xmlids = [
    ("website_sale.group_show_uom_price", "product.group_show_uom_price"),
    ("website_sale.base_unit_action", "product.base_unit_action"),
    ("product.uom_uom_form_view_inherit", "product.uom_uom_view_form"),
]

_renamed_fields = [
    ("product.supplierinfo", "product_supplierinfo", "product_uom_id", "uom_id"),
]

_copied_columns = {
    "product_category": [
        ("complete_name", None, None),
    ],
    "product_pricelist_item": [
        ("compute_price", None, None),
        ("price_discount", None, None),
    ],
}


def initialize_stock_light_fields(env):
    """
    The v20 product module got some stock light functionality. If the columns don't
    exist, this DB probably doesn't want this, so initialize columns with values that
    disable it
    """
    if not openupgrade_tools.column_exists(env.cr, "product_template", "is_storable"):
        openupgrade.add_columns(
            env,
            [
                ("product.template", "is_storable", "boolean", False),
            ],
        )
    if not openupgrade_tools.column_exists(env.cr, "product_product", "qty_available"):
        default = None
        if not openupgrade.is_module_installed(env.cr, "stock"):
            # don't prefill when stock is installed so it can recompute only null values
            # to allow preseeing
            default = {str(company.id): 0 for company in env["res.company"].search([])}

        openupgrade.add_columns(
            env,
            [
                ("product.product", "qty_available", "json", json.dumps(default)),
            ],
        )


def product_template_barcode(env):
    """
    Set product.template#barcode from product.product
    """
    openupgrade.add_columns(
        env,
        [
            ("product.template", "barcode", "char"),
        ],
    )
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE product_template
        SET barcode=template2barcode.barcode
        FROM (
            SELECT product_template.id, MIN(product_product.barcode) barcode
            FROM product_template
            JOIN product_product ON product_product.product_tmpl_id=product_template.id
            GROUP BY product_template.id
            HAVING COUNT(1) = 1
        ) template2barcode
        WHERE template2barcode.id=product_template.id
        """,
    )


@openupgrade.migrate()
def migrate(env, version):
    openupgrade.rename_xmlids(env.cr, _renamed_xmlids)
    openupgrade.rename_fields(env, _renamed_fields)
    openupgrade.copy_columns(env.cr, _copied_columns)
    initialize_stock_light_fields(env)
    product_template_barcode(env)
