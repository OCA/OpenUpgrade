env = locals().get("env")
company = env.ref("base.main_company")
unit = env.ref("uom.product_uom_unit")
dozen = env.ref("uom.product_uom_dozen")

vendor = env["res.partner"].create({"name": "OU20 vendor"})
product = env["product.product"].create(
    {
        "name": "OU20 purchased bolt",
        "type": "consu",
        "uom_id": unit.id,
        "uom_ids": [(6, 0, dozen.ids)],
        "purchase_method": "purchase",
    }
)


accounts = env["account.account"].with_company(company)
tax_account = accounts.search([("account_type", "=", "asset_current")], limit=1)
expense_account = accounts.search([("account_type", "=", "expense")], limit=1)


def repartition(non_deductible):
    lines = [
        (0, 0, {"repartition_type": "base", "factor_percent": 100}),
        (
            0,
            0,
            {
                "repartition_type": "tax",
                "factor_percent": 100 - non_deductible,
                "account_id": tax_account.id,
                "use_in_tax_closing": True,
            },
        ),
    ]
    if non_deductible:
        lines.append(
            (
                0,
                0,
                {
                    "repartition_type": "tax",
                    "factor_percent": non_deductible,
                    "account_id": expense_account.id,
                    "use_in_tax_closing": False,
                },
            )
        )
    return lines


# half of this tax is not deductible
tax = env["account.tax"].create(
    {
        "name": "OU20 purchase tax 10% half deductible",
        "type_tax_use": "purchase",
        "amount_type": "percent",
        "amount": 10,
        "company_id": company.id,
        "invoice_repartition_line_ids": repartition(50),
        "refund_repartition_line_ids": repartition(50),
    }
)
plain_tax = env["account.tax"].create(
    {
        "name": "OU20 purchase tax 10%",
        "type_tax_use": "purchase",
        "amount_type": "percent",
        "amount": 10,
        "company_id": company.id,
        "invoice_repartition_line_ids": repartition(0),
        "refund_repartition_line_ids": repartition(0),
    }
)


def order(name, taxes, confirm=False):
    po = env["purchase.order"].create(
        {
            "partner_id": vendor.id,
            "partner_ref": name,
            "company_id": company.id,
            "order_line": [
                (
                    0,
                    0,
                    {
                        "display_type": "line_section",
                        "name": "OU20 section",
                        "product_qty": 0,
                    },
                ),
                (
                    0,
                    0,
                    {
                        "product_id": product.id,
                        "name": "OU20 bolts in dozens",
                        "product_qty": 2,
                        "product_uom_id": dozen.id,
                        "price_unit": 120,
                        "tax_ids": [(6, 0, taxes.ids)],
                        "date_planned": "2026-03-02 10:00:00",
                    },
                ),
                (
                    0,
                    0,
                    {
                        "product_id": product.id,
                        "name": "OU20 bolts in units",
                        "product_qty": 5,
                        "product_uom_id": unit.id,
                        "price_unit": 11,
                        "tax_ids": [(6, 0, taxes.ids)],
                        "date_planned": "2026-03-05 10:00:00",
                    },
                ),
            ],
        }
    )
    if confirm:
        po.button_confirm()
    return po


order("OU20 confirmed", tax, confirm=True)
order("OU20 draft", plain_tax)
# a translation of a template subject that v20 changes, written directly as the
# language doesn't need to be installed
env.cr.execute(
    """
    UPDATE mail_template
    SET subject=subject || jsonb_build_object('fr_FR', 'OU20 translation')
    WHERE id=%s
    """,
    (env.ref("purchase.email_template_edi_purchase").id,),
)
env["ir.filters"].create(
    {
        "name": "OU20 purchase report",
        "model_id": "purchase.report",
        "user_ids": False,
        "domain": f"[('product_uom_id', '=', {dozen.id})]",
        "context": "{'group_by': ['product_uom_id'], 'pivot_measures': ['__count']}",
    }
)
env.cr.commit()
