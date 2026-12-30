# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from openupgradelib import openupgrade


def purchase_order_line_non_deductible_tax(env):
    """
    The pre-migration starts non_deductible_tax at 0. Compute it for the lines
    with a non deductible tax (a tax repartition line not used in the tax
    closing), directly or as child of a group of taxes. These lines get their
    amounts from the v20 tax computation, like the ORM would do for all lines.
    """
    taxes = (
        env["account.tax"]
        .with_context(active_test=False)
        .search([])
        .filtered(
            lambda tax: (
                tax.non_deductible_amount
                or any(child.non_deductible_amount for child in tax.children_tax_ids)
            )
        )
    )
    if not taxes:
        return
    lines = env["purchase.order.line"].search(
        [("tax_ids", "in", taxes.ids), ("display_type", "=", False)]
    )
    if lines:
        env.add_to_compute(
            env["purchase.order.line"]._fields["non_deductible_tax"], lines
        )
        lines.flush_recordset(["non_deductible_tax"])


@openupgrade.migrate()
def migrate(env, version):
    openupgrade.load_data(env, "purchase", "20.0.1.2/noupdate_changes.xml")
    openupgrade.delete_record_translations(
        env.cr, "purchase", ["email_template_edi_purchase"], ["subject"]
    )
    purchase_order_line_non_deductible_tax(env)
