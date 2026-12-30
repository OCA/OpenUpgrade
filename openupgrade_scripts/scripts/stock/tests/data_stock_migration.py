env = locals().get("env")
company = env.ref("base.main_company")
other_company = env["res.company"].create({"name": "OU20 stock company"})
warehouse = env["stock.warehouse"].search([("company_id", "=", company.id)], limit=1)
stock_location = warehouse.lot_stock_id
customers = env.ref("stock.stock_location_customers")
unit = env.ref("uom.product_uom_unit")
dozen = env.ref("uom.product_uom_dozen")

# the reception report for a user of a group implying the report group only
# (the setting is off)
reception_group = env["res.groups"].create(
    {
        "name": "OU20 reception report",
        "implied_ids": [(6, 0, env.ref("stock.group_reception_report").ids)],
    }
)
env["res.users"].with_context(no_reset_password=True).create(
    {
        "name": "OU20 stock manager",
        "login": "ou20_stock_manager",
        "group_ids": [
            (6, 0, (env.ref("stock.group_stock_manager") | reception_group).ids)
        ],
    }
)

products = env["product.product"].create(
    [
        {
            "name": "OU20 untracked",
            "type": "consu",
            "is_storable": True,
            "uom_id": unit.id,
            "uom_ids": [(6, 0, dozen.ids)],
        },
        {
            "name": "OU20 lot",
            "type": "consu",
            "is_storable": True,
            "tracking": "lot",
            "uom_id": unit.id,
        },
        {
            "name": "OU20 consumable",
            "type": "consu",
            "is_storable": False,
            "uom_id": unit.id,
        },
    ]
)
untracked, lot_product, consumable = products
# a tracking left on a product that isn't storable
env.cr.execute(
    "UPDATE product_template SET tracking = 'lot' WHERE id = %s",
    (consumable.product_tmpl_id.id,),
)
lot = env["stock.lot"].create(
    {"name": "OU20-LOT-1", "product_id": lot_product.id, "company_id": company.id}
)
quants = env["stock.quant"].with_context(inventory_mode=True)
quants.create(
    {
        "product_id": untracked.id,
        "location_id": stock_location.id,
        "inventory_quantity": 100,
    }
).action_apply_inventory()
quants.create(
    {
        "product_id": lot_product.id,
        "location_id": stock_location.id,
        "lot_id": lot.id,
        "inventory_quantity": 10,
    }
).action_apply_inventory()

# a move in dozens of a product kept in units: 2 dozens reserved = 24 units
move = env["stock.move"].create(
    {
        "product_id": untracked.id,
        "product_uom": dozen.id,
        "product_uom_qty": 2,
        "location_id": stock_location.id,
        "location_dest_id": stock_location.id,
        "origin": "OU20 dozens",
    }
)
move._action_confirm()
move._action_assign()

# a move that is part of a chain to the customers
env["stock.move"].create(
    {
        "product_id": untracked.id,
        "product_uom_qty": 1,
        "location_id": stock_location.id,
        "location_dest_id": stock_location.id,
        "location_final_id": customers.id,
        "origin": "OU20 final location",
    }
)


def deliver_lot(partner, quantity):
    delivery = env["stock.picking"].create(
        {
            "picking_type_id": warehouse.out_type_id.id,
            "partner_id": partner.id,
            "location_id": stock_location.id,
            "location_dest_id": customers.id,
            "move_ids": [
                (
                    0,
                    0,
                    {
                        "product_id": lot_product.id,
                        "product_uom_qty": quantity,
                        "location_id": stock_location.id,
                        "location_dest_id": customers.id,
                    },
                )
            ],
        }
    )
    delivery.action_confirm()
    delivery.action_assign()
    delivery.move_ids.picked = True
    delivery.button_validate()
    return delivery


# the lot leaves in a delivery to a customer, and in one to a partner that
# belongs to another company by now
delivery = deliver_lot(env["res.partner"].create({"name": "OU20 lot customer"}), 2)
foreign_customer = env["res.partner"].create({"name": "OU20 foreign customer"})
deliver_lot(foreign_customer, 1)
env.cr.execute(
    "UPDATE res_partner SET company_id = %s WHERE id = %s",
    (other_company.id, foreign_customer.id),
)

# scrap reason tags with v19 hex colors (the default is '#3C3C3C')
tags = env["stock.scrap.reason.tag"].create(
    [
        {"name": "OU20 red", "color": "#FF0000"},
        {"name": "OU20 short", "color": "#abc"},
        {"name": "OU20 invalid", "color": "red"},
        {"name": "OU20 default"},
        {"name": "OU20 empty"},
    ]
)
env.cr.execute(
    "UPDATE stock_scrap_reason_tag SET color = NULL WHERE id = %s", (tags[4].id,)
)

# a done scrap with tags, a message and an attachment
done_scrap = env["stock.scrap"].create(
    {
        "product_id": untracked.id,
        "scrap_qty": 2,
        "origin": "OU20 scrap done",
        "scrap_reason_tag_ids": [(6, 0, tags[:2].ids)],
    }
)
done_scrap.action_validate()
done_scrap.message_post(body="OU20 scrap note")
env["ir.attachment"].create(
    {
        "name": "ou20_scrap_done.txt",
        "raw": b"OU20",
        "res_model": "stock.scrap",
        "res_id": done_scrap.id,
    }
)

# draft scraps: one in dozens with replenishment, one of a lot from a done picking
env["stock.scrap"].create(
    {
        "product_id": untracked.id,
        "product_uom_id": dozen.id,
        "scrap_qty": 3,
        "origin": "OU20 scrap draft",
        "should_replenish": True,
        "scrap_reason_tag_ids": [(6, 0, tags[2].ids)],
    }
)
env["stock.scrap"].create(
    {
        "product_id": lot_product.id,
        "lot_id": lot.id,
        "scrap_qty": 1,
        "picking_id": delivery.id,
    }
)

# operation types: one shows the reception report, the others print product
# labels in v19 formats
env["stock.picking.type"].create(
    [
        {
            "name": "OU20 reception",
            "code": "incoming",
            "sequence_code": "OU20IN",
            "warehouse_id": warehouse.id,
            "company_id": company.id,
            "auto_show_reception_report": True,
        },
        {
            "name": "OU20 dymo labels",
            "code": "incoming",
            "sequence_code": "OU20DY",
            "warehouse_id": warehouse.id,
            "company_id": company.id,
            "auto_print_product_labels": True,
            "product_label_format": "dymo",
        },
        {
            "name": "OU20 zpl labels",
            "code": "incoming",
            "sequence_code": "OU20ZP",
            "warehouse_id": warehouse.id,
            "company_id": company.id,
            "auto_print_product_labels": True,
            "product_label_format": "zplxprice",
        },
    ]
)

# shipping policy as set in the sales settings, and for one company
if "sale.order" in env and "picking_policy" in env["sale.order"]._fields:
    env["ir.default"].set("sale.order", "picking_policy", "one")
    env["ir.default"].set(
        "sale.order", "picking_policy", "direct", company_id=other_company.id
    )

# a batch transfer, where batch transfers are installed
if "stock.picking.batch" in env:
    env["stock.picking.batch"].create(
        {"description": "OU20 batch", "company_id": company.id}
    )
env.cr.commit()
