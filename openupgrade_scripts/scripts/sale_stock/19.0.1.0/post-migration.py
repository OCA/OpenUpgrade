# Copyright 2026 Hunki Enterprises BV
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from openupgradelib import openupgrade


def sale_order_delivery_status(env):
    """Set the new 'cancel' status on orders with all their pickings cancelled"""
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE sale_order so
        SET delivery_status = 'cancel'
        FROM (
            SELECT sale_id
            FROM stock_picking
            WHERE sale_id IS NOT NULL
            GROUP BY sale_id
            HAVING bool_and(state = 'cancel')
        ) sp
        WHERE sp.sale_id = so.id AND so.delivery_status IS NULL
        """,
    )


@openupgrade.migrate()
def migrate(env, version):
    openupgrade.load_data(env, "sale_stock", "19.0.1.0/noupdate_changes.xml")
    openupgrade.m2o_to_x2m(
        env.cr,
        env["sale.order"],
        "sale_order",
        "stock_reference_ids",
        "procurement_group_id",
    )
    openupgrade.m2o_to_x2m(
        env.cr, env["sale.order.line"], "sale_order_line", "route_ids", "route_id"
    )
    sale_order_delivery_status(env)
