env = locals().get("env")
project = env["project.project"].create(
    {"name": "OU20 shared project", "privacy_visibility": "portal"}
)
partners = env["res.partner"].create(
    [{"name": "OU20 collaborator full"}, {"name": "OU20 collaborator limited"}]
)
env["project.collaborator"].create(
    [
        {"project_id": project.id, "partner_id": partners[0].id},
        {
            "project_id": project.id,
            "partner_id": partners[1].id,
            "limited_access": True,
        },
    ]
)
stages = env["project.task.type"].create(
    [{"name": "OU20 stage 1", "sequence": 1}, {"name": "OU20 stage 2", "sequence": 2}]
)
project.type_ids = stages
task = env["project.task"].create(
    {"name": "OU20 task", "project_id": project.id, "stage_id": stages[0].id}
)
env.cr.commit()
task.stage_id = stages[1]
env.cr.commit()
env.cr.execute(
    """
    UPDATE project_task SET create_date=now() AT TIME ZONE 'UTC' - interval '5 days'
    WHERE id=%s
    """,
    (task.id,),
)
env.cr.execute(
    """
    UPDATE mail_tracking_value
    SET create_date=now() AT TIME ZONE 'UTC' - interval '2 days'
    WHERE mail_message_id IN (
        SELECT id FROM mail_message WHERE model='project.task' AND res_id=%s
    )
    """,
    (task.id,),
)
# internal followers of a project visible to invited users only: the one of the
# project's company becomes team member, the one of another company doesn't
private_project = env["project.project"].create(
    {
        "name": "OU20 private project",
        "privacy_visibility": "followers",
        "company_id": env.company.id,
    }
)
other_company = env["res.company"].create({"name": "OU20 other company"})
project_user_groups = [
    (6, 0, [env.ref("base.group_user").id, env.ref("project.group_project_user").id])
]
follower_users = env["res.users"].create(
    [
        {
            "name": "OU20 project follower",
            "login": "ou20_project_follower",
            "company_id": env.company.id,
            "company_ids": [(6, 0, env.company.ids)],
            "group_ids": project_user_groups,
        },
        {
            "name": "OU20 project follower other company",
            "login": "ou20_project_follower_other_company",
            "company_id": other_company.id,
            "company_ids": [(6, 0, other_company.ids)],
            "group_ids": project_user_groups,
        },
    ]
)
private_project.message_subscribe(partner_ids=follower_users.partner_id.ids)
# a group added by hand to a menu whose v19 group is dropped stays
hand_added_group = env["res.groups"].create(
    {"name": "OU20 hand-added project menu group"}
)
env.ref("project.menu_project_config_project_stage").group_ids = [
    (4, hand_added_group.id)
]
# a translation of the assignment message that v20 changes, written directly as the
# language doesn't need to be installed
env.cr.execute(
    """
    UPDATE ir_ui_view
    SET arch_db=arch_db || jsonb_build_object('fr_FR', '<div>OU20 translation</div>')
    WHERE id=%s
    """,
    (env.ref("project.project_message_user_assigned").id,),
)
env.cr.commit()
