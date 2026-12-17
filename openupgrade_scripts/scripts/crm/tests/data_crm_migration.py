env = locals().get("env")
salesman = env.ref("sales_team.group_sale_salesman")
users = env["res.users"].create(
    [
        {
            "name": f"OU20 sales {name}",
            "login": f"ou20_sales_{name}",
            "group_ids": [(6, 0, salesman.ids)],
        }
        for name in ("optout", "limited")
    ]
)
team = env["crm.team"].create({"name": "OU20 team"})
env["crm.team.member"].create(
    [
        {
            "crm_team_id": team.id,
            "user_id": users[0].id,
            "assignment_optout": True,
            "assignment_max": 25,
        },
        {"crm_team_id": team.id, "user_id": users[1].id, "assignment_max": 15},
    ]
)
# a group added by hand to a menu whose v19 group is dropped stays
hand_added_group = env["res.groups"].create({"name": "OU20 hand-added crm menu group"})
env.ref("crm.menu_crm_lead_stage_act").group_ids = [(4, hand_added_group.id)]
stages = env["crm.stage"].search([], order="sequence, id", limit=2)
lead = env["crm.lead"].create(
    {"name": "OU20 lead", "type": "opportunity", "stage_id": stages[0].id}
)
env.cr.commit()
lead.stage_id = stages[1]
env.cr.commit()
# the lead was created three days ago and changed its stage one day ago
env.cr.execute(
    """
    UPDATE crm_lead SET create_date=now() AT TIME ZONE 'UTC' - interval '3 days'
    WHERE id=%s
    """,
    (lead.id,),
)
env.cr.execute(
    """
    UPDATE mail_tracking_value
    SET create_date=now() AT TIME ZONE 'UTC' - interval '1 day'
    WHERE mail_message_id IN (
        SELECT id FROM mail_message WHERE model='crm.lead' AND res_id=%s
    )
    """,
    (lead.id,),
)
env.cr.commit()
