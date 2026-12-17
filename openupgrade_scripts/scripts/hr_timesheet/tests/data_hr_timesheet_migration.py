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
# a project with allocated time and a task without, with 2 hours spent on the task
allocated_project = env["project.project"].create(
    {
        "name": "OU20 hr_timesheet allocated project",
        "allow_timesheets": True,
        "allocated_hours": 10,
    }
)
unallocated_task = env["project.task"].create(
    {
        "name": "OU20 hr_timesheet task without allocation",
        "project_id": allocated_project.id,
    }
)
env["account.analytic.line"].create(
    {
        "name": "OU20 hr_timesheet line without allocation",
        "project_id": allocated_project.id,
        "task_id": unallocated_task.id,
        "employee_id": env["hr.employee"]
        .create({"name": "OU20 hr_timesheet employee"})
        .id,
        "unit_amount": 2.0,
    }
)
env.cr.commit()
# translations of texts that v20 changes, written directly as the language doesn't
# need to be installed
for xml_id in (
    "hr_timesheet.group_hr_timesheet_approver",
    "hr_timesheet.group_hr_timesheet_user",
    "hr_timesheet.group_timesheet_manager",
):
    env.cr.execute(
        """
        UPDATE res_groups
        SET comment=COALESCE(comment, '{}'::jsonb)
            || jsonb_build_object('fr_FR', 'OU20 translation')
        WHERE id=%s
        """,
        (env.ref(xml_id).id,),
    )
env.cr.commit()
