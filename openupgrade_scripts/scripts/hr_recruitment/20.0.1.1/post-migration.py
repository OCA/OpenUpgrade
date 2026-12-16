# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import json

from openupgradelib import openupgrade


def hr_job_favorite_recruiter_ids(env):
    """
    hr.job#favorite_user_ids (res.users) -> #favorite_recruiter_ids (hr.employee):
    the users' employees in the job's company; favorites of users without employee
    in that company are dropped and reported
    """
    if not openupgrade.table_exists(env.cr, "job_favorite_user_rel"):
        return
    openupgrade.logged_query(
        env.cr,
        """
        INSERT INTO job_favorite_recruiter_rel (job_id, recruiter_id)
        SELECT DISTINCT job_favorite_user_rel.job_id, employee.id
        FROM job_favorite_user_rel
        JOIN hr_job ON hr_job.id=job_favorite_user_rel.job_id
        JOIN LATERAL (
            SELECT hr_employee.id FROM hr_employee
            WHERE hr_employee.user_id=job_favorite_user_rel.user_id
            AND hr_employee.company_id=hr_job.company_id
            ORDER BY hr_employee.active DESC, hr_employee.id
            LIMIT 1
        ) employee ON TRUE
        ON CONFLICT DO NOTHING
        """,
    )
    env.cr.execute(
        """
        SELECT COUNT(*) FROM job_favorite_user_rel rel
        JOIN hr_job ON hr_job.id = rel.job_id
        WHERE NOT EXISTS (
            SELECT 1 FROM hr_employee
            WHERE hr_employee.user_id = rel.user_id
            AND hr_employee.company_id = hr_job.company_id
        )
        """
    )
    lost = env.cr.fetchone()[0]
    if lost:
        openupgrade.message(
            env.cr,
            "hr_recruitment",
            "hr_job",
            "favorite_recruiter_ids",
            "%s favorites of job positions are dropped: their user has no employee "
            "in the company of the job position",
            lost,
        )


def _merge_options(kept, prop):
    """Union of the selection/tags options of two definitions of a property"""
    for key in ("selection", "tags"):
        if prop.get(key):
            known = {option[0] for option in kept.get(key) or []}
            kept[key] = (kept.get(key) or []) + [
                option for option in prop[key] if option[0] not in known
            ]


def res_company_applicant_properties_definition(env):
    """
    The applicant properties are defined per company in v20, not per job. Join the
    definitions of the jobs for the job's company and for every company of its
    applicants (v20 reads the definition of the applicant's company). The values on
    the applicants are keyed by the property names and stay valid. Definitions of a
    property in several jobs are joined, with the union of their options
    """
    cr = env.cr
    if not openupgrade.column_exists(cr, "hr_job", "applicant_properties_definition"):
        return
    cr.execute(
        """
        SELECT companies.company_id, hr_job.applicant_properties_definition
        FROM hr_job
        JOIN LATERAL (
            SELECT hr_job.company_id
            UNION
            SELECT DISTINCT hr_applicant.company_id FROM hr_applicant
            WHERE hr_applicant.job_id=hr_job.id
        ) companies ON companies.company_id IS NOT NULL
        WHERE hr_job.applicant_properties_definition IS NOT NULL
        AND jsonb_typeof(hr_job.applicant_properties_definition)='array'
        AND jsonb_array_length(hr_job.applicant_properties_definition) > 0
        ORDER BY companies.company_id, hr_job.id
        """
    )
    per_company = {}
    for company_id, definition in cr.fetchall():
        properties = per_company.setdefault(company_id, {})
        for prop in definition:
            kept = properties.get(prop.get("name"))
            if not kept:
                properties[prop.get("name")] = dict(prop)
            elif kept.get("type") != prop.get("type"):
                openupgrade.message(
                    cr,
                    "hr_recruitment",
                    "hr_job",
                    "applicant_properties_definition",
                    "Property %s has different types in jobs of company %s",
                    prop.get("name"),
                    company_id,
                )
            else:
                _merge_options(kept, prop)
    for company_id, properties in per_company.items():
        cr.execute(
            "SELECT applicant_properties_definition FROM res_company WHERE id=%s",
            (company_id,),
        )
        row = cr.fetchone()
        existing = {prop.get("name") for prop in (row and row[0] or [])}
        properties = {
            name: prop for name, prop in properties.items() if name not in existing
        }
        if not properties:
            continue
        openupgrade.logged_query(
            cr,
            """
            UPDATE res_company
            SET applicant_properties_definition=COALESCE(
                applicant_properties_definition, '[]'::jsonb
            ) || %s::jsonb
            WHERE id=%s
            """,
            (json.dumps(list(properties.values())), company_id),
        )


@openupgrade.migrate()
def migrate(env, version):
    openupgrade.load_data(env, "hr_recruitment", "20.0.1.1/noupdate_changes.xml")
    openupgrade.delete_record_translations(
        env.cr,
        "hr_recruitment",
        [
            "email_template_data_applicant_congratulations",
            "email_template_data_applicant_interest",
            "email_template_data_applicant_not_interested",
            "email_template_data_applicant_refuse",
        ],
        ["body_html"],
    )
    openupgrade.delete_record_translations(
        env.cr, "hr_recruitment", ["degree_graduate"], ["name"]
    )
    hr_job_favorite_recruiter_ids(env)
    res_company_applicant_properties_definition(env)
