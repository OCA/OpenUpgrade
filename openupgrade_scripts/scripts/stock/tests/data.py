env = locals().get("env")
user_id = env.ref("base.user_demo").id
for model in ("product.template", "product.product"):
    env["ir.default"].set(model, "type", "product", user_id=user_id)
warehouse = env.ref("stock.warehouse0")
admin = env.ref("base.user_admin")
for name, trigger, user in (
    ("auto", "auto", env.user),
    ("manual", "manual", admin),
    ("manual_unedited", "manual", env.user),
):
    product = env["product.product"].create(
        {"name": f"Orderpoint {name}", "type": "product"}
    )
    orderpoint = env["stock.warehouse.orderpoint"].create(
        {
            "product_id": product.id,
            "warehouse_id": warehouse.id,
            "location_id": warehouse.lot_stock_id.id,
            "trigger": trigger,
        }
    )
    orderpoint.with_user(user).qty_to_order = 42
    env["ir.model.data"]._update_xmlids(
        [
            {
                "xml_id": f"openupgrade_test_stock.orderpoint_{name}",
                "record": orderpoint,
            }
        ]
    )
env.cr.commit()
