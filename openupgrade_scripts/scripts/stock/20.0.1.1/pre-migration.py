# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from openupgradelib import openupgrade

_renamed_fields = [
    ("stock.move", "stock_move", "product_uom", "uom_id"),
    ("stock.move", "stock_move", "location_final_id", "forecasted_location_id"),
    ("stock.move.line", "stock_move_line", "product_uom_id", "uom_id"),
    (
        "stock.picking.type",
        "stock_picking_type",
        "auto_show_reception_report",
        "auto_show_allocation_report",
    ),
]

_product_label_format_mapping = [
    # v19 dymo labels always showed the price, zpl ones used the normal template
    ("dymo", "barcode_dymo_price"),
    ("2x7xprice", "barcode_2x7_price"),
    ("4x7xprice", "barcode_4x7_price"),
    ("4x12", "barcode_4x12"),
    ("4x12xprice", "barcode_4x12_price"),
    ("zpl", "barcode_zpl_normal"),
    ("zplxprice", "barcode_zpl_normal_price"),
]


def auto_show_allocation_report(env):
    """
    The v19 reception report only showed up for users of the deleted group
    stock.group_reception_report. Keep the flag only where somebody had that
    group, directly or by a group implying it: internal users (the setting) or an
    active user. Else the v20 allocation report would start to pop up where it
    never did. Only on the run that renames the field: the group is gone after
    the first run. Manufacturing operation types depended on a group of mrp,
    whose pre-migration handles them.
    """
    openupgrade.logged_query(
        env.cr,
        """
        WITH RECURSIVE report_groups AS (
            SELECT res_id AS id FROM ir_model_data
            WHERE model = 'res.groups' AND module = 'stock'
            AND name = 'group_reception_report'
            UNION
            SELECT rel.gid
            FROM res_groups_implied_rel rel
            JOIN report_groups ON report_groups.id = rel.hid
        )
        UPDATE stock_picking_type
        SET auto_show_allocation_report = FALSE
        WHERE auto_show_allocation_report
        AND code != 'mrp_operation'
        AND NOT EXISTS (
            SELECT 1
            FROM report_groups
            JOIN ir_model_data user_group
                ON user_group.res_id = report_groups.id
                AND user_group.model = 'res.groups'
                AND user_group.module = 'base'
                AND user_group.name = 'group_user'
        )
        AND NOT EXISTS (
            SELECT 1
            FROM res_groups_users_rel rel
            JOIN report_groups ON report_groups.id = rel.gid
            JOIN res_users ru ON ru.id = rel.uid AND ru.active
        )
        """,
    )


def stock_picking_type_product_label_format(env):
    """
    The product label formats are built from barcode type, sheet and options in
    v20 ('barcode_2x7_price'); the v19 keys ('2x7xprice') would break the
    automatic printing of product labels. The old value stays in the legacy
    column.
    """
    legacy = openupgrade.get_legacy_name("product_label_format")
    if not openupgrade.column_exists(env.cr, "stock_picking_type", legacy):
        openupgrade.copy_columns(
            env.cr, {"stock_picking_type": [("product_label_format", None, None)]}
        )
    openupgrade.map_values(
        env.cr,
        legacy,
        "product_label_format",
        _product_label_format_mapping,
        table="stock_picking_type",
    )


def stock_move_quantity_product_uom(env):
    """
    New stored computed field (merged from the OCA module
    stock_move_quantity_product_uom, whose values stay). Fill it here instead
    of letting the ORM compute every move: the new column gets 0 at once (no
    table rewrite), then only moves with a quantity are converted like
    uom.uom#_compute_quantity, rounded HALF-UP to the "Product Unit" digits.
    """
    if openupgrade.column_exists(env.cr, "stock_move", "quantity_product_uom"):
        return
    openupgrade.logged_query(
        env.cr,
        """
        ALTER TABLE stock_move ADD COLUMN quantity_product_uom numeric DEFAULT 0;
        ALTER TABLE stock_move ALTER COLUMN quantity_product_uom DROP DEFAULT;
        """,
    )
    env.cr.execute("SELECT digits FROM decimal_precision WHERE name = 'Product Unit'")
    row = env.cr.fetchone()
    digits = row[0] if row else 2
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE stock_move sm
        SET quantity_product_uom = ROUND(
            CASE
                WHEN sm.uom_id = pt.uom_id THEN sm.quantity
                ELSE sm.quantity * move_uom.factor / product_uom.factor
            END,
            %(digits)s
        )
        FROM product_product pp, product_template pt, uom_uom move_uom,
            uom_uom product_uom
        WHERE sm.quantity != 0
        AND pp.id = sm.product_id
        AND pt.id = pp.product_tmpl_id
        AND move_uom.id = sm.uom_id
        AND product_uom.id = pt.uom_id
        AND product_uom.factor != 0
        """,
        {"digits": digits},
    )


def stock_scrap_reason_tag_color(env):
    """
    color is an integer in v20 with the default 0x3C3C3C, a hex string like
    '#3C3C3C' in v19. Odoo can't cast the column and would abort the update.
    Convert '#RRGGBB' and '#RGB' (with or without '#') to the RGB integer, as the
    v20 default suggests; empty or other values get the v20 default. The old
    value stays in the legacy column.
    """
    env.cr.execute(
        """
        SELECT data_type FROM information_schema.columns
        WHERE table_schema = current_schema()
        AND table_name = 'stock_scrap_reason_tag' AND column_name = 'color'
        """
    )
    row = env.cr.fetchone()
    if not row or row[0] == "integer":
        return
    legacy = openupgrade.get_legacy_name("color")
    if not openupgrade.column_exists(env.cr, "stock_scrap_reason_tag", legacy):
        openupgrade.copy_columns(
            env.cr, {"stock_scrap_reason_tag": [("color", None, None)]}
        )
    openupgrade.logged_query(
        env.cr,
        r"""
        ALTER TABLE stock_scrap_reason_tag
        ALTER COLUMN color DROP DEFAULT,
        ALTER COLUMN color TYPE integer USING (
            CASE
                WHEN btrim(color) ~* '^#?[0-9a-f]{6}$'
                THEN ('x' || lpad(ltrim(btrim(color), '#'), 8, '0'))::bit(32)::integer
                WHEN btrim(color) ~* '^#?[0-9a-f]{3}$'
                THEN ('x' || lpad(regexp_replace(
                    ltrim(btrim(color), '#'), '(.)', '\1\1', 'g'
                ), 8, '0'))::bit(32)::integer
                ELSE 3947580
            END
        )
        """,
    )


def product_template_tracking(env):
    """
    'none' (tracked by quantity) is gone: v20 stores no value instead and the
    field is no longer required. Non-storable products have no tracking in v20
    (compute: is_storable and tracking).
    """
    if not openupgrade.column_exists(env.cr, "product_template", "tracking"):
        return
    openupgrade.logged_query(
        env.cr, "ALTER TABLE product_template ALTER COLUMN tracking DROP NOT NULL"
    )
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE product_template
        SET tracking = NULL
        WHERE tracking = 'none'
        OR (tracking IS NOT NULL AND is_storable IS NOT TRUE)
        """,
    )


@openupgrade.migrate()
def migrate(env, version):
    reception_report = openupgrade.column_exists(
        env.cr, "stock_picking_type", "auto_show_reception_report"
    )
    openupgrade.rename_fields(env, _renamed_fields)
    if reception_report:
        auto_show_allocation_report(env)
    stock_picking_type_product_label_format(env)
    stock_move_quantity_product_uom(env)
    stock_scrap_reason_tag_color(env)
    product_template_tracking(env)
