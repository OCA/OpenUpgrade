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

    def test_remaining_hours(self):
        """
        Test that a task without allocated time in a project with allocated time
        has the v20 remaining hours: minus the time spent
        """
        task = self.env["project.task"].search(
            [("name", "=", "OU20 hr_timesheet task without allocation")]
        )
        self.assertTrue(task, "test data missing")
        self.assertEqual(task.effective_hours, 2.0)
        self.assertEqual(task.remaining_hours, -2.0)
        task._compute_remaining_hours()
        self.assertEqual(task.remaining_hours, -2.0)

    def test_outdated_translations_deleted(self):
        """
        Test that the outdated translations of the texts changed by the noupdate
        changes are gone (the module's v20 translations are loaded after the
        migration script)
        """
        self.env.flush_all()
        for xml_id in (
            "hr_timesheet.group_hr_timesheet_approver",
            "hr_timesheet.group_hr_timesheet_user",
            "hr_timesheet.group_timesheet_manager",
        ):
            self.env.cr.execute(
                "SELECT comment->>'fr_FR' FROM res_groups WHERE id=%s",
                (self.env.ref(xml_id).id,),
            )
            self.assertNotIn("OU20 translation", self.env.cr.fetchone()[0] or "")
