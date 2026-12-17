# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import ast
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


def mail_alias_recruiter_id(env):
    """
    Aliases of job positions create applicants with the defaults of the alias. v19
    stored the job's recruiter user as 'user_id' in them
    (addons/hr_recruitment/models/hr_job.py:283 @19.0); hr.applicant has no user_id
    in v20, and v20 only sets its own keys, now 'recruiter_id' (hr_job.py:315-320
    @20.0), so mail to the alias fails on create. Replace 'user_id' by
    'recruiter_id': the job's recruiter for aliases of jobs, as v20 sets it, else the
    employee of the user (dropped and reported when there is none)
    """
    cr = env.cr
    cr.execute(
        """
        SELECT mail_alias.id, mail_alias.alias_defaults, hr_job.id,
            hr_job.recruiter_id
        FROM mail_alias
        JOIN ir_model ON ir_model.id = mail_alias.alias_model_id
        LEFT JOIN hr_job ON hr_job.alias_id = mail_alias.id
        WHERE ir_model.model = 'hr.applicant'
        AND mail_alias.alias_defaults LIKE %s
        """,
        ("%user_id%",),
    )
    for alias_id, text, job_id, job_recruiter_id in cr.fetchall():
        try:
            defaults = ast.literal_eval(text)
        except (ValueError, SyntaxError):
            continue
        if not isinstance(defaults, dict) or "user_id" not in defaults:
            continue
        user_id = defaults.pop("user_id")
        if job_id:
            defaults["recruiter_id"] = job_recruiter_id or False
        elif user_id and not defaults.get("recruiter_id"):
            cr.execute(
                """
                SELECT id FROM hr_employee
                WHERE user_id = %s AND (company_id = %s OR %s IS NULL)
                ORDER BY active DESC, id LIMIT 1
                """,
                (user_id, defaults.get("company_id"), defaults.get("company_id")),
            )
            row = cr.fetchone()
            if row:
                defaults["recruiter_id"] = row[0]
            else:
                openupgrade.message(
                    cr,
                    "hr_recruitment",
                    "mail_alias",
                    "alias_defaults",
                    "Alias %s loses its recruiter, user %s has no employee",
                    alias_id,
                    user_id,
                )
        cr.execute(
            "UPDATE mail_alias SET alias_defaults = %s WHERE id = %s",
            (str(defaults), alias_id),
        )


def hr_recruitment_degree_graduate(env):
    """
    v20 renames the degree 'Graduate' to 'Secondary Education'
    (addons/hr_recruitment/data/hr_recruitment_data.xml:5-9 @20.0); degree names are
    unique (addons/hr_recruitment/models/hr_recruitment_degree.py:14-17 @20.0).
    Rename it only when it still has its v19 name and the new name is free; the
    translations of the old name are dropped, so that the new ones are loaded
    """
    degree = env.ref("hr_recruitment.degree_graduate", raise_if_not_found=False)
    if not degree:
        return
    cr = env.cr
    cr.execute(
        """
        SELECT
            (SELECT name->>'en_US' FROM hr_recruitment_degree WHERE id = %(id)s),
            EXISTS (
                SELECT 1 FROM hr_recruitment_degree
                WHERE id != %(id)s AND name->>'en_US' = 'Secondary Education'
            )
        """,
        {"id": degree.id},
    )
    name, taken = cr.fetchone()
    if name != "Graduate" or taken:
        openupgrade.message(
            cr,
            "hr_recruitment",
            "hr_recruitment_degree",
            "name",
            "Degree %s keeps its name %r, as it was renamed or the v20 name "
            "'Secondary Education' is taken",
            degree.id,
            name,
        )
        return
    openupgrade.logged_query(
        cr,
        """
        UPDATE hr_recruitment_degree
        SET name = jsonb_build_object('en_US', 'Secondary Education')
        WHERE id = %s
        """,
        (degree.id,),
    )
    degree.invalidate_recordset(["name"])


@openupgrade.migrate()
def migrate(env, version):
    # the transformation leaves out the name of degree_graduate, see
    # hr_recruitment_degree_graduate
    openupgrade.load_data(
        env,
        "hr_recruitment",
        "20.0.1.1/noupdate_changes.xml",
        xml_transformation_filename="20.0.1.1/noupdate_changes-transformation.xml",
    )
    openupgrade.delete_record_translations(
        env.cr, "hr_recruitment", ["applicant_hired_template"], ["arch_db"]
    )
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
    hr_recruitment_degree_graduate(env)
    hr_job_favorite_recruiter_ids(env)
    res_company_applicant_properties_definition(env)
    mail_alias_recruiter_id(env)
