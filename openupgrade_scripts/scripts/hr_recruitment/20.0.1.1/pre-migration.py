# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from openupgradelib import openupgrade

# pylint: disable=odoo-addons-relative-import
from odoo.addons.openupgrade_scripts.duration_tracking import fill_duration_tracking

_added_columns = [
    ("hr.applicant", "recruiter_id", "many2one", None, "hr_applicant"),
]


def hr_applicant_recruiter_id(env):
    """
    hr.applicant#user_id (res.users) is replaced by #recruiter_id (hr.employee), a
    stored field computed from the job's recruiter. Keep the applicant's own
    recruiter: the user's employee in the applicant's company
    """
    cr = env.cr
    openupgrade.logged_query(
        cr,
        """
        UPDATE hr_applicant
        SET recruiter_id=(
            SELECT hr_employee.id FROM hr_employee
            WHERE hr_employee.user_id=hr_applicant.user_id
            AND (
                hr_employee.company_id=hr_applicant.company_id
                OR hr_applicant.company_id IS NULL
            )
            ORDER BY hr_employee.active DESC, hr_employee.id
            LIMIT 1
        )
        WHERE recruiter_id IS NULL AND user_id IS NOT NULL
        """,
    )
    cr.execute(
        "SELECT count(*) FROM hr_applicant "
        "WHERE user_id IS NOT NULL AND recruiter_id IS NULL"
    )
    lost = cr.fetchone()[0]
    if lost:
        openupgrade.message(
            cr,
            "hr_recruitment",
            "hr_applicant",
            "recruiter_id",
            "%s applicants lose their recruiter, the user has no employee in the "
            "applicant's company",
            lost,
        )


def hr_recruitment_degree_diploma(env):
    """
    v20 adds the degree 'Diploma' (addons/hr_recruitment/data/
    hr_recruitment_data.xml:10-14 @20.0); degree names are unique
    (addons/hr_recruitment/models/hr_recruitment_degree.py:14-17 @20.0), so a
    database with such a degree fails on the update. Give the existing degree the
    XML-ID of the new one
    """
    openupgrade.logged_query(
        env.cr,
        """
        INSERT INTO ir_model_data (module, name, model, res_id, noupdate)
        SELECT 'hr_recruitment', 'degree_diploma', 'hr.recruitment.degree', id, TRUE
        FROM hr_recruitment_degree WHERE name->>'en_US' = 'Diploma'
        ORDER BY id LIMIT 1
        ON CONFLICT DO NOTHING
        """,
    )


@openupgrade.migrate()
def migrate(env, version):
    openupgrade.add_columns(env, _added_columns)
    hr_applicant_recruiter_id(env)
    fill_duration_tracking(env, "hr.applicant", "hr_applicant")
    hr_recruitment_degree_diploma(env)
