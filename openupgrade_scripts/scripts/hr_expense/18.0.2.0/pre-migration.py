# Copyright 2025 Tecnativa - Pedro M. Baeza
# Copyright 2026 Tecnativa - Víctor Martínez
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl)
from openupgradelib import openupgrade


@openupgrade.migrate()
def migrate(env, version):
    openupgrade.logged_query(
        env.cr,
        "UPDATE hr_expense SET payment_mode='own_account' WHERE payment_mode IS NULL",
    )
    # We define the product as a deductible expense
    # In v17, the expense_product_id field was used; now, the product with
    # default_code=EXP_GEN is used.
    # We will assign that code to the product that was defined in v17.
    # We left the `default_code` field empty for products that had one (EXP_GEN).
    # Get the distinct expense products configured in v17.
    env.cr.execute(
        """
        SELECT DISTINCT expense_product_id
        FROM res_company
        WHERE expense_product_id IS NOT NULL
        """
    )
    expense_product_ids = [product_id for (product_id,) in env.cr.fetchall()]
    if expense_product_ids:
        # Remove EXP_GEN from existing expense products that are not among
        # the products configured in v17, so they do not take precedence
        # over the previously configured products.
        env.cr.execute(
            """
            UPDATE product_product pp
            SET default_code = NULL
            FROM product_template pt
            WHERE pp.product_tmpl_id = pt.id
                AND pp.default_code = 'EXP_GEN'
                AND pt.active IS TRUE
                AND pt.can_be_expensed IS TRUE
                AND pp.id NOT IN %s
            """,
            (tuple(expense_product_ids),),
        )
        # Assign EXP_GEN to the products previously configured as default
        # expense products.
        # https://github.com/odoo/odoo/blob/626f9b79d3d0514be5d325a50984ad3997c67fe0/addons/hr_expense/models/hr_expense.py#L578
        env.cr.execute(
            """
            UPDATE product_product
            SET default_code = 'EXP_GEN'
            WHERE id IN %s
            """,
            (tuple(expense_product_ids),),
        )
