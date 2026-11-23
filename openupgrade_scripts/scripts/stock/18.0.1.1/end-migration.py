# Copyright 2025 ForgeFlow S.L. (https://www.forgeflow.com)
# Copyright 2026 Binhex <https://www.binhex.cloud>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from openupgradelib import openupgrade


def convert_product_type_defaults(env):
    openupgrade.logged_query(
        env.cr,
        """
        INSERT INTO ir_default (field_id, user_id, company_id, condition, json_value)
        SELECT sf.id, d.user_id, d.company_id, d.condition, 'true'
        FROM ir_default d
        JOIN ir_model_fields tf ON tf.id = d.field_id
        JOIN ir_model_fields sf
            ON sf.model = tf.model AND sf.name = 'is_storable'
        WHERE tf.name = 'type'
            AND tf.model IN ('product.template', 'product.product')
            AND d.json_value = '"product"'
            AND NOT EXISTS (
                SELECT 1
                FROM ir_default existing
                WHERE existing.field_id = sf.id
                    AND existing.user_id IS NOT DISTINCT FROM d.user_id
                    AND existing.company_id IS NOT DISTINCT FROM d.company_id
                    AND existing.condition IS NOT DISTINCT FROM d.condition
            )
        """,
    )
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE ir_default
        SET json_value = '"consu"'
        WHERE json_value = '"product"'
            AND field_id IN (
                SELECT id
                FROM ir_model_fields
                WHERE name = 'type'
                    AND model IN ('product.template', 'product.product')
            )
        """,
    )


def fill_stock_picking_type_default_locations(env):
    PickingType = env["stock.picking.type"].with_context(active_test=False)
    picking_types = PickingType.search([("default_location_src_id", "=", False)])
    picking_types._compute_default_location_src_id()
    picking_types = PickingType.search([("default_location_dest_id", "=", False)])
    picking_types._compute_default_location_dest_id()


@openupgrade.migrate()
def migrate(env, version):
    convert_product_type_defaults(env)
    fill_stock_picking_type_default_locations(env)
