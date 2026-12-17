env = locals().get("env")
Groups = env["res.groups"]
if not Groups.search_count([("name", "=", "OU20 hand-added contacts menu group")]):
    # a group added by hand to a menu whose v19 group is dropped stays
    hand_added_group = Groups.create({"name": "OU20 hand-added contacts menu group"})
    env.ref("contacts.menu_contacts").group_ids = [(4, hand_added_group.id)]
# the city menu of base_address_extended moves to contacts and keeps its record
city_menu = env.ref("base_address_extended.menu_res_city", raise_if_not_found=False)
if city_menu:
    env["ir.config_parameter"].set_param(
        "openupgrade_test_contacts.city_menu_id", city_menu.id
    )
env.cr.commit()
