from odoo import fields
from odoo.tests import TransactionCase

from odoo.addons.openupgrade_framework import openupgrade_test


@openupgrade_test
class TestProjectMigration(TransactionCase):
    def test_collaborator_access_mode(self):
        """
        Test that full collaborators get advanced edit and limited ones are removed
        """
        project = self.env["project.project"].search(
            [("name", "=", "OU20 shared project")]
        )
        self.assertEqual(
            project.collaborator_ids.mapped(
                lambda c: (c.partner_id.name, c.access_mode)
            ),
            [("OU20 collaborator full", "advanced_edit")],
        )
        self.env.cr.execute(
            """
            SELECT count(*) FROM openupgrade_legacy_20_0_project_collaborator_limited
            WHERE project_id=%s
            """,
            (project.id,),
        )
        self.assertEqual(self.env.cr.fetchone()[0], 1)
        self.assertTrue(
            self.env.ref("project.project_task_rule_portal_project_sharing").active
        )

    def test_duration_tracking(self):
        """
        Test that the time spent in previous stages comes from the tracking history
        and that the last stage update of projects is the date of the last change
        """
        task = self.env["project.task"].search([("name", "=", "OU20 task")])
        stage_1 = self.env["project.task.type"].search([("name", "=", "OU20 stage 1")])
        self.assertEqual(task.duration_tracking["s"], task.stage_id.id)
        self.assertAlmostEqual(
            task.duration_tracking[str(stage_1.id)], 3 * 24 * 60, delta=5
        )
        project = task.project_id
        self.assertEqual(project.duration_tracking["s"], project.stage_id.id or 0)
        self.assertEqual(
            project.date_last_stage_update,
            fields.Datetime.to_datetime(project.duration_tracking["d"]),
        )

    def test_allowed_internal_users(self):
        """
        Test that internal followers of a project visible to invited users become
        team members when they belong to the project's company
        """
        project = self.env["project.project"].search(
            [("name", "=", "OU20 private project")]
        )
        user = self.env["res.users"].search([("login", "=", "ou20_project_follower")])
        other_company_user = self.env["res.users"].search(
            [("login", "=", "ou20_project_follower_other_company")]
        )
        self.assertIn(user, project.allowed_internal_user_ids)
        self.assertNotIn(other_company_user, project.allowed_internal_user_ids)
        project.with_user(user).check_access("read")

    def test_noupdate_changes(self):
        """
        Test that the noupdate changes are loaded
        """
        self.assertEqual(
            self.env.ref("project.mail_template_data_project_task").email_layout_xmlid,
            "mail.mail_notification_light",
        )
        # the outdated translation of the changed assignment message is gone (the
        # module's v20 translations are loaded after the migration script)
        self.env.flush_all()
        self.env.cr.execute(
            "SELECT arch_db->>'fr_FR' FROM ir_ui_view WHERE id=%s",
            (self.env.ref("project.project_message_user_assigned").id,),
        )
        self.assertNotIn("OU20 translation", self.env.cr.fetchone()[0] or "")

    def test_menu_groups_v19_dropped(self):
        """
        Test that the project stages group of v19 is removed from the menu of the
        project stages and that a group added by hand stays
        """
        menu = self.env.ref("project.menu_project_config_project_stage")
        self.assertNotIn(self.env.ref("project.group_project_stages"), menu.group_ids)
        hand_added = self.env["res.groups"].search(
            [("name", "=", "OU20 hand-added project menu group")]
        )
        self.assertTrue(hand_added)
        self.assertIn(hand_added, menu.group_ids)
