env = locals().get("env")
Groups = env["res.groups"]
if not Groups.search_count([("name", "=", "OU20 hand-added contacts menu group")]):
    # a group added by hand to a menu whose v19 group is dropped stays
    hand_added_group = Groups.create({"name": "OU20 hand-added contacts menu group"})
    env.ref("contacts.menu_contacts").group_ids = [(4, hand_added_group.id)]
env.cr.commit()
