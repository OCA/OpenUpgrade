env = locals().get("env")
# a product in the "PoS" category, and a category created by a user below it
# with a product of its own
pos_category = env.ref("point_of_sale.product_category_pos")
user_category = env["product.category"].create(
    {"name": "Test user PoS subcategory", "parent_id": pos_category.id}
)
env["product.template"].create(
    {"name": "Test product in PoS category", "categ_id": pos_category.id}
)
env["product.template"].create(
    {"name": "Test product in user PoS subcategory", "categ_id": user_category.id}
)
env.cr.commit()
