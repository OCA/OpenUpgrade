# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from openupgradelib import openupgrade


def product_template_service_tracking(env):
    """
    product.template#create_repair is replaced by the 'repair' value of
    product.template#service_tracking
    """
    env.cr.execute(
        """
        UPDATE product_template
        SET service_tracking='repair'
        WHERE create_repair AND COALESCE(service_tracking, 'no')='no'
        """
    )


@openupgrade.migrate()
def migrate(env, version):
    openupgrade.m2o_to_x2m(
        env.cr,
        env["repair.order"],
        "repair_order",
        "reference_ids",
        "procurement_group_id",
    )
    product_template_service_tracking(env)
