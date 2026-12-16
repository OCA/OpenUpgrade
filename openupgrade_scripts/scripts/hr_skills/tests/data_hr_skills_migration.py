env = locals().get("env")
if not env["mail.activity"].search([("summary", "=", "OU20 upload the certification")]):
    employee = env["hr.employee"].create({"name": "OU20 certification employee"})
    env["mail.activity"].create(
        {
            "res_model_id": env["ir.model"]._get_id("hr.employee"),
            "res_id": employee.id,
            "activity_type_id": env.ref(
                "hr_skills.mail_activity_data_upload_certification"
            ).id,
            "summary": "OU20 upload the certification",
            "user_id": env.ref("base.user_admin").id,
        }
    )
env.cr.commit()
