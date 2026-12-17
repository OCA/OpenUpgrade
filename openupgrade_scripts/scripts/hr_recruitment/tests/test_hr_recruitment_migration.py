import ast
from datetime import timedelta

from odoo import fields
from odoo.tests import TransactionCase

from odoo.addons.openupgrade_framework import openupgrade_test


@openupgrade_test
class TestHrRecruitmentMigration(TransactionCase):
    def _applicant(self, name):
        return self.env["hr.applicant"].search([("partner_name", "=", name)])

    def test_recruiter(self):
        """
        Test that the applicant's user becomes its recruiter employee, and that an
        applicant whose user had no employee is not given the job's recruiter
        """
        employee = self.env["hr.employee"].search(
            [("name", "=", "OU20 recruiter employee")]
        )
        self.assertEqual(
            self._applicant("OU20 applicant employee").recruiter_id, employee
        )
        self.assertFalse(self._applicant("OU20 applicant no employee").recruiter_id)
        job = self.env["hr.job"].search([("name", "=", "OU20 recruitment job")])
        self.assertEqual(job.recruiter_id, employee)

    def test_alias_defaults(self):
        """
        Test that the alias of a job position creates applicants: its defaults have
        the job's recruiter instead of the v19 user
        """
        job = self.env["hr.job"].search([("name", "=", "OU20 recruitment job")])
        self.assertTrue(job.alias_id, "test data missing")
        defaults = ast.literal_eval(job.alias_id.alias_defaults)
        self.assertNotIn("user_id", defaults)
        self.assertEqual(defaults["recruiter_id"], job.recruiter_id.id)
        applicant = self.env["hr.applicant"].create(
            dict(defaults, partner_name="OU20 applicant from alias")
        )
        self.assertEqual(applicant.job_id, job)
        self.assertEqual(applicant.recruiter_id, job.recruiter_id)

    def test_degrees(self):
        """
        Test that an existing degree with the name of a new v20 degree becomes that
        degree, and that 'Graduate' gets its v20 name
        """
        diploma_id = (
            self.env["ir.config_parameter"]
            .sudo()
            .get_int("openupgrade_test_hr_recruitment.diploma_id")
        )
        self.assertTrue(diploma_id, "test data missing")
        self.assertEqual(self.env.ref("hr_recruitment.degree_diploma").id, diploma_id)
        self.assertEqual(
            self.env["hr.recruitment.degree"].search_count([("name", "=", "Diploma")]),
            1,
        )
        self.assertEqual(
            self.env.ref("hr_recruitment.degree_graduate")
            .with_context(lang="en_US")
            .name,
            "Secondary Education",
        )

    def test_favorites(self):
        """
        Test that favorite users become favorite employees, and that a favorite
        user without employee is dropped
        """
        employee = self.env["hr.employee"].search(
            [("name", "=", "OU20 recruiter employee")]
        )
        job = self.env["hr.job"].search([("name", "=", "OU20 recruitment job")])
        self.assertEqual(job.favorite_recruiter_ids, employee)

    def test_applicant_properties(self):
        """
        Test that the job's property definitions move to the company and the
        applicants keep their values
        """
        applicant = self._applicant("OU20 applicant employee")
        definition = applicant.company_id.applicant_properties_definition
        self.assertIn("ou20prop", [prop["name"] for prop in definition])
        self.assertEqual(
            applicant.applicant_properties.get("ou20prop"),
            "OU20 applicant employee value",
        )

    def test_applicant_properties_options_joined(self):
        """
        Test that the definitions of a property in several jobs of a company are
        joined with the union of their options
        """
        job = self.env["hr.job"].search(
            [("name", "=", "OU20 recruitment job options a")]
        )
        definition = {
            prop["name"]: prop
            for prop in job.company_id.applicant_properties_definition
        }
        self.assertEqual(
            sorted(option[0] for option in definition["ou20select"]["selection"]),
            ["a", "b"],
        )

    def test_duration_tracking(self):
        """
        Test that the time spent in previous stages comes from the tracking history
        """
        applicant = self._applicant("OU20 applicant stages")
        tracking = applicant.duration_tracking
        self.assertEqual(tracking["s"], applicant.stage_id.id)
        self.assertTrue(applicant.last_stage_id)
        self.assertAlmostEqual(
            tracking[str(applicant.last_stage_id.id)], 2 * 24 * 60, delta=5
        )
        changed = fields.Datetime.to_datetime(tracking["d"])
        self.assertAlmostEqual(
            changed, fields.Datetime.now() - timedelta(days=1), delta=timedelta(hours=2)
        )

    def test_outdated_translations_deleted(self):
        """
        Test that the outdated translations of the texts changed by the noupdate
        changes are gone (the module's v20 translations are loaded after the
        migration script)
        """
        self.env.flush_all()
        for xml_id in ("hr_recruitment.applicant_hired_template",):
            self.env.cr.execute(
                "SELECT arch_db->>'fr_FR' FROM ir_ui_view WHERE id=%s",
                (self.env.ref(xml_id).id,),
            )
            self.assertNotIn("OU20 translation", self.env.cr.fetchone()[0] or "")
