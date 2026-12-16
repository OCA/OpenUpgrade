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
