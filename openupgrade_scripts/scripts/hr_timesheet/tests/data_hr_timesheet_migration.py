env = locals().get("env")
# a shared project with a collaborator: project sharing is in use
project = env["project.project"].create(
    {"name": "OU20 timesheet shared project", "privacy_visibility": "portal"}
)
env["project.collaborator"].create(
    {
        "project_id": project.id,
        "partner_id": env["res.partner"]
        .create({"name": "OU20 timesheet collaborator"})
        .id,
    }
)
env.cr.commit()
