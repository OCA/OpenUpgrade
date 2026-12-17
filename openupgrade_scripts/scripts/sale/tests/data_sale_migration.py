import logging

from odoo import Command

env = locals().get("env")
_logger = logging.getLogger("openupgrade.tests")
Template = env["product.template"]
Company = env["res.company"]
if "sale_delay" in Template._fields and not Template.search(
    [("name", "=like", "OU20 sale_delay %")]
):
    parent = Company.search([], order="id", limit=1)
    try:
        with env.cr.savepoint():
            # a branch of the product's company can use the product as well
            branch = Company.create(
                {"name": "OU20 sale_delay branch", "parent_id": parent.id}
            )
            # a default lead time: an explicit 0 differs from the fallback
            env["ir.default"].set(
                "product.template", "sale_delay", 5, company_id=branch.id
            )
    except Exception as e:  # noqa: BLE001
        _logger.warning("no branch company for the sale_delay test: %s", e)
    Template.create(
        [
            {"name": "OU20 sale_delay shared", "sale_delay": 7},
            {"name": "OU20 sale_delay zero", "sale_delay": 0},
            {
                "name": "OU20 sale_delay company",
                "sale_delay": 3,
                "company_id": parent.id,
            },
        ]
    )

if not Template.search([("name", "=", "OU20 reinvoice at cost")]):
    product = Template.create(
        {"name": "OU20 reinvoice at cost", "expense_policy": "cost", "sale_ok": True}
    )
    partner = env["res.partner"].create({"name": "OU20 sale partner"})
    Order = env["sale.order"]
    no_payment = Order.create(
        {
            "partner_id": partner.id,
            "client_order_ref": "OU20 no online payment",
            "order_line": [
                Command.create(
                    {"display_type": "line_section", "name": "OU20 section"}
                ),
                Command.create(
                    {"product_id": product.product_variant_id.id, "product_uom_qty": 1}
                ),
            ],
        }
    )
    with_payment = Order.create(
        {"partner_id": partner.id, "client_order_ref": "OU20 online payment"}
    )
    env.flush_all()
    env.cr.execute(
        """
        UPDATE sale_order
        SET require_payment = (id = %s), prepayment_percent = 0.5
        WHERE id IN %s
        """,
        (with_payment.id, (no_payment.id, with_payment.id)),
    )
    env["ir.config_parameter"].set_param("sale.automatic_invoice", "True")
    try:
        with env.cr.savepoint():
            # a company with its own invoicing policy and prices tax included
            company = Company.create(
                {"name": "OU20 sale company", "account_price_include": "tax_included"}
            )
            env["ir.default"].set(
                "product.template", "invoice_policy", "delivery", company_id=company.id
            )
            empty_policy = Template.create(
                {"name": "OU20 invoice policy empty", "company_id": company.id}
            )
            Order.with_company(company).create(
                {
                    "partner_id": partner.id,
                    "company_id": company.id,
                    "client_order_ref": "OU20 tax included",
                }
            )
            env.flush_all()
            env.cr.execute(
                "UPDATE product_template SET invoice_policy = NULL WHERE id = %s",
                (empty_policy.id,),
            )
            env["ir.config_parameter"].set_param(
                "openupgrade_test_sale.delivery_company", str(company.id)
            )
    except Exception as e:  # noqa: BLE001
        _logger.warning("no company for the invoicing policy test: %s", e)
env.cr.commit()
