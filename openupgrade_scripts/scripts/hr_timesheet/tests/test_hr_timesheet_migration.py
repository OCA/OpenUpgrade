from odoo.tests import TransactionCase

from odoo.addons.openupgrade_framework import openupgrade_test


@openupgrade_test
class TestHrTimesheetMigration(TransactionCase):
    def test_noupdate_changes(self):
        """
        Test that the noupdate changes are loaded: the full access of project
        managers to analytic lines is inactive like on a new install, and the groups
        have their v20 description
        """
        self.assertFalse(
            self.env.ref("project.account_analytic_line_rule_manager").active
        )
        self.assertEqual(
            self.env.ref("hr_timesheet.group_hr_timesheet_user").comment,
            "Can only manage their own timesheets.",
        )

    def test_portal_timesheet_rule(self):
        """
        Test that the portal timesheet rule is active as projects are shared with
        collaborators
        """
        self.assertTrue(
            self.env["project.collaborator"].search_count(
                [("project_id.name", "=", "OU20 timesheet shared project")]
            )
        )
        self.assertTrue(
            self.env.ref("hr_timesheet.timesheet_line_rule_portal_user").active
        )

    def test_access_rules(self):
        """
        Test that the portal rule reads timesheets of shared projects
        """
        portal_rule = self.env.ref("hr_timesheet.timesheet_line_rule_portal_user")
        self.assertEqual(portal_rule.operation, "r")
        self.assertIn("collaborator_ids", portal_rule.domain)
