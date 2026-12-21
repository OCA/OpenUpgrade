env = locals().get("env")
# server action with multiple children
parent_action1 = env["ir.actions.server"].create(
    {
        "name": "test server action 1",
        "state": "multi",
        "model_id": env.ref("base.model_ir_module_module").id,
        "child_ids": [
            (
                0,
                0,
                {
                    "name": "child action 1",
                    "model_id": env.ref("base.model_ir_module_module").id,
                },
            ),
            (
                0,
                0,
                {
                    "name": "child action 2",
                    "model_id": env.ref("base.model_ir_module_module").id,
                },
            ),
        ],
    }
)
parent_action1.copy(
    {
        "name": "test server action 2",
        "child_ids": [
            (6, 0, parent_action1.child_ids.ids),
            (
                0,
                0,
                {
                    "name": "child action 3",
                    "model_id": env.ref("base.model_ir_module_module").id,
                },
            ),
        ],
    }
)
env.cr.commit()

# a child action shared by two parents, with fields and a many2many that are
# defined by modules other than base (mail's activity fields, partner_ids)
shared_child = env["ir.actions.server"].create(
    {
        "name": "shared child action",
        "state": "next_activity",
        "model_id": env.ref("base.model_res_partner").id,
        "activity_type_id": env.ref("mail.mail_activity_data_todo").id,
        "activity_summary": "shared child summary",
        "groups_id": [(6, 0, [env.ref("base.group_system").id])],
    }
)
follower_child = env["ir.actions.server"].create(
    {
        "name": "shared follower child action",
        "state": "followers",
        "model_id": env.ref("base.model_res_partner").id,
        "partner_ids": [(6, 0, [env.ref("base.partner_admin").id])],
    }
)
for number in (1, 2):
    env["ir.actions.server"].create(
        {
            "name": f"shared child parent {number}",
            "state": "multi",
            "model_id": env.ref("base.model_res_partner").id,
            "child_ids": [(6, 0, (shared_child + follower_child).ids)],
        }
    )
env.cr.commit()
