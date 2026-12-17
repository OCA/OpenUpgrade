from datetime import timedelta

from odoo import fields

env = locals().get("env")
company = env.ref("base.main_company")
env = env(context=dict(env.context, allowed_company_ids=company.ids))


def done_move(product, qty, origin="OU20 valuation", uom=None):
    vals = {
        "product_id": product.id,
        "product_uom_qty": qty,
        "location_id": inventory.id,
        "location_dest_id": location.id,
        "origin": origin,
    }
    if uom:
        vals["product_uom"] = uom.id
    move = env["stock.move"].create(vals)
    move._action_confirm()
    move.quantity = qty
    move.picked = True
    move._action_done()
    return move


def entry(ref, lines, date=None):
    vals = {
        "ref": ref,
        "journal_id": journal.id,
        "line_ids": [
            (
                0,
                0,
                {
                    "name": f"{ref} {product.name}",
                    "account_id": acc.id,
                    "product_id": product.id,
                    "debit": debit,
                    "credit": credit,
                },
            )
            for product, acc, debit, credit in lines
        ],
    }
    if date:
        vals["date"] = date
    return env["account.move"].create(vals)


def link(account_move, moves):
    env.cr.execute(
        "UPDATE stock_move SET account_move_id = %s WHERE id IN %s",
        (account_move.id, tuple(moves.ids)),
    )


if not env["product.category"].search([("name", "=", "OU20 standard cost")]):
    journal = env["account.journal"].search(
        [("type", "=", "general"), ("company_id", "=", company.id)], limit=1
    )
    account = env["account.account"].search(
        [("company_ids", "in", company.ids), ("account_type", "=", "asset_current")],
        limit=1,
    )
    counterpart = env["account.account"].search(
        [("company_ids", "in", company.ids), ("account_type", "=", "expense")],
        limit=1,
    )
    location = (
        env["stock.warehouse"]
        .search([("company_id", "=", company.id)], limit=1)
        .lot_stock_id
    )
    inventory = env["stock.location"].search(
        [("usage", "=", "inventory"), ("company_id", "=", company.id)], limit=1
    )
    standard = env["product.category"].create(
        {"name": "OU20 standard cost", "property_cost_method": "standard"}
    )
    average = env["product.category"].create(
        {"name": "OU20 average cost", "property_cost_method": "average"}
    )
    product_a, product_b, product_c, costed = env["product.product"].create(
        [
            {
                "name": f"OU20 {name}",
                "type": "consu",
                "is_storable": True,
                "standard_price": cost,
                "categ_id": standard.id,
            }
            for name, cost in (
                ("valued A", 10),
                ("valued B", 9),
                ("valued C", 5),
                ("costed", 8),
            )
        ]
    )

    # one valuation entry for a move of A and a move of B: linked by product
    link(
        entry(
            "OU20 valuation single",
            [
                (product_a, account, 20, 0),
                (product_a, counterpart, 0, 20),
                (product_b, account, 27, 0),
                (product_b, counterpart, 0, 27),
            ],
        ),
        done_move(product_a, 2) | done_move(product_b, 3),
    )
    # one valuation entry for two moves of C of different value: linked by amount
    link(
        entry(
            "OU20 valuation by amount",
            [
                (product_c, account, 5, 0),
                (product_c, counterpart, 0, 5),
                (product_c, account, 10, 0),
                (product_c, counterpart, 0, 10),
            ],
        ),
        done_move(product_c, 1) | done_move(product_c, 2),
    )
    # one valuation entry for two moves of C of equal value: not linked
    link(
        entry(
            "OU20 valuation equal",
            [
                (product_c, account, 5, 0),
                (product_c, counterpart, 0, 5),
                (product_c, account, 5, 0),
                (product_c, counterpart, 0, 5),
            ],
        ),
        done_move(product_c, 1) | done_move(product_c, 1),
    )

    # two value changes of a done move of 1 dozen (12 units at 9)
    dozen_move = done_move(
        product_b, 1, "OU20 valuation dozen", env.ref("uom.product_uom_dozen")
    )
    env["product.value"].create({"move_id": dozen_move.id, "value": 120})
    env["product.value"].create({"move_id": dozen_move.id, "value": 144})

    # two cost changes of a product created with a cost
    costed.standard_price = 10
    costed.standard_price = 12

    # two cost changes of each of two lots of a product valued by lot
    lot_product = env["product.product"].create(
        {
            "name": "OU20 lot valued",
            "type": "consu",
            "is_storable": True,
            "tracking": "lot",
            "lot_valuated": True,
            "categ_id": average.id,
        }
    )
    for lot_name, costs in (("OU20 lot 1", (5, 6)), ("OU20 lot 2", (7, 8))):
        lot = env["stock.lot"].create(
            {
                "name": lot_name,
                "product_id": lot_product.id,
                "company_id": company.id,
            }
        )
        for cost in costs:
            lot.standard_price = cost

    # closing entries of the inventory valuation: one posted on its date, one
    # dated some days before it was posted
    # timezone of the company as res.company._get_company_tz computes it, which
    # older 19.0 builds don't have (odoo/odoo@b408d8174f); company.tz is related
    # to partner_id.tz in 19.0
    today = fields.Datetime.context_timestamp(
        company.with_context(tz=company.partner_id.tz or env.user.tz or "UTC"),
        fields.Datetime.now(),
    ).date()
    past = entry(
        "OU20 closing past",
        [(product_a, account, 5, 0), (product_a, counterpart, 0, 5)],
        today - timedelta(days=3),
    )
    closing = entry(
        "OU20 closing",
        [(product_a, account, 5, 0), (product_a, counterpart, 0, 5)],
        today,
    )
    # posted in a later transaction, so that the state change is tracked
    env.cr.commit()
    (past | closing).action_post()
    env["ir.config_parameter"].sudo().set_param(
        f"{company.id}.stock_valuation_closing_ids", f"{past.id},{closing.id}"
    )
env.cr.commit()
