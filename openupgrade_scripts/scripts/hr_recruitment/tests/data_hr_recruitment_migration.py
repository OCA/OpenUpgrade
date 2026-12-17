env = locals().get("env")
company = env.ref("base.main_company")
with_employee, without_employee = env["res.users"].create(
    [
        {"name": "OU20 recruiter employee", "login": "ou20_rec_employee"},
        {"name": "OU20 recruiter no employee", "login": "ou20_rec_none"},
    ]
)
env["hr.employee"].create(
    {
        "name": "OU20 recruiter employee",
        "user_id": with_employee.id,
        "company_id": company.id,
    }
)
job = env["hr.job"].create(
    {
        "name": "OU20 recruitment job",
        "company_id": company.id,
        "user_id": with_employee.id,
        "favorite_user_ids": [(6, 0, (with_employee | without_employee).ids)],
        "applicant_properties_definition": [
            {"name": "ou20prop", "type": "char", "string": "OU20 property"}
        ],
    }
)
for user, name in (
    (with_employee, "OU20 applicant employee"),
    (without_employee, "OU20 applicant no employee"),
):
    env["hr.applicant"].create(
        {
            "partner_name": name,
            "job_id": job.id,
            "user_id": user.id,
            "company_id": company.id,
            "applicant_properties": {"ou20prop": f"{name} value"},
        }
    )
# the same selection property in two jobs of the company, with different options
for option in ("a", "b"):
    env["hr.job"].create(
        {
            "name": f"OU20 recruitment job options {option}",
            "company_id": company.id,
            "applicant_properties_definition": [
                {
                    "name": "ou20select",
                    "type": "selection",
                    "string": "OU20 selection",
                    "selection": [[option, f"OU20 option {option}"]],
                }
            ],
        }
    )
stages = env["hr.recruitment.stage"].search(
    ["|", ("job_ids", "=", False), ("job_ids", "in", job.ids)],
    order="sequence, id",
    limit=2,
)
tracked = env["hr.applicant"].create(
    {
        "partner_name": "OU20 applicant stages",
        "job_id": job.id,
        "company_id": company.id,
        "stage_id": stages[0].id,
    }
)
# a degree with the name of a degree v20 adds
diploma = env["hr.recruitment.degree"].search([("name", "=", "Diploma")], limit=1)
if not diploma:
    diploma = env["hr.recruitment.degree"].create({"name": "Diploma"})
env["ir.config_parameter"].set_param(
    "openupgrade_test_hr_recruitment.diploma_id", diploma.id
)
env.cr.commit()
tracked.stage_id = stages[1]
env.cr.commit()
# the applicant was created three days ago and changed its stage one day ago
env.cr.execute(
    """
    UPDATE hr_applicant SET create_date=now() AT TIME ZONE 'UTC' - interval '3 days'
    WHERE id=%s
    """,
    (tracked.id,),
)
env.cr.execute(
    """
    UPDATE mail_tracking_value
    SET create_date=now() AT TIME ZONE 'UTC' - interval '1 day'
    WHERE mail_message_id IN (
        SELECT id FROM mail_message WHERE model='hr.applicant' AND res_id=%s
    )
    """,
    (tracked.id,),
)
env.cr.commit()
# translations of texts that v20 changes, written directly as the language doesn't
# need to be installed
for xml_id in ("hr_recruitment.applicant_hired_template",):
    env.cr.execute(
        """
        UPDATE ir_ui_view
        SET arch_db=COALESCE(arch_db, '{}'::jsonb)
            || jsonb_build_object('fr_FR', '<div>OU20 translation</div>')
        WHERE id=%s
        """,
        (env.ref(xml_id).id,),
    )
env.cr.commit()
