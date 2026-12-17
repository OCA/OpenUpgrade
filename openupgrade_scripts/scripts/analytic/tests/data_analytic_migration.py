env = locals().get("env")
Partner = env["res.partner"]
if not Partner.search([("name", "=like", "OU20 analytic partner %")]):
    plan = env["account.analytic.plan"].search([], order="id", limit=1)
    account = env["account.analytic.account"].create(
        {"name": "OU20 analytic account", "plan_id": plan.id}
    )
    empty, with_distribution = Partner.create(
        [
            {"name": "OU20 analytic partner empty"},
            {"name": "OU20 analytic partner distribution"},
        ]
    )
    env["account.analytic.distribution.model"].create(
        [
            # applies nothing
            {"partner_id": empty.id},
            {
                "partner_id": with_distribution.id,
                "analytic_distribution": {str(account.id): 100},
            },
        ]
    )
    # the project plan renamed by the users
    env.ref("analytic.analytic_plan_projects").with_context(
        lang="en_US"
    ).name = "OU20 projects"
env.cr.commit()
