# Copyright 2026 Hunki Enterprises BV
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from openupgradelib import openupgrade


def product_template_attribute_value_excluded_value_ids(env):
    """
    Fill product.template.attribute.value#excluded_value_ids
    from v19 product.template.attribute.exclusion
    """
    # TODO: test this
    openupgrade.logged_query(
        env.cr,
        """
        INSERT INTO product_template_attribute_excluded_value_ids_rel
        (
            product_template_attribute_value_id,
            excluded_product_template_attribute_value_id
        )
        SELECT
            v19_exclusion.product_template_attribute_value_id,
            v19_exclusion_rel.product_template_attribute_value_id
        FROM
            product_attr_exclusion_value_ids_rel v19_exclusion_rel
        JOIN
            product_template_attribute_exclusion v19_exclusion
        ON
            v19_exclusion_rel.product_template_attribute_exclusion_id=v19_exclusion.id
        """,
    )


def product_pricelist_item(env):
    """
    For compute_price, v19 percentage is equivalent with v20 discount, in that
    case price_discount needs to be set from percent_price.
    v19 formula maps to v20 markup
    """
    # TODO: test this
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE product_pricelist_item
        SET price_discount=percent_price
        WHERE compute_price='percentage'
        """,
    )

    openupgrade.map_values(
        env.cr,
        openupgrade.get_legacy_name("compute_price"),
        "compute_price",
        [("percentage", "discount"), ("formula", "markup")],
        table="product_pricelist_item",
    )


@openupgrade.migrate()
def migrate(env, version):
    product_template_attribute_value_excluded_value_ids(env)
    product_pricelist_item(env)
