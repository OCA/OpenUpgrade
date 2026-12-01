env = locals().get("env")
user_id = env.ref("base.user_demo").id
for model in ("product.template", "product.product"):
    env["ir.default"].set(model, "type", "product", user_id=user_id)
env.cr.commit()
