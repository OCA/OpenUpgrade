from datetime import timedelta

from odoo import fields
from odoo.tests import TransactionCase

from odoo.addons.openupgrade_framework import openupgrade_test


@openupgrade_test
class TestCrmMigration(TransactionCase):
    def test_assignment_optout(self):
        """
        Test that opted out members are out of rotation, the others keep their
        capacity
        """
        members = self.env["crm.team.member"].search(
            [("crm_team_id.name", "=", "OU20 team")]
        )
        optout = members.filtered(lambda m: m.user_id.login == "ou20_sales_optout")
        limited = members.filtered(lambda m: m.user_id.login == "ou20_sales_limited")
        self.assertEqual(optout.assignment_rules, "opt-out")
        self.assertEqual(optout.assignment_max, 0)
        self.assertEqual(limited.assignment_rules, "limited")
        self.assertEqual(limited.assignment_max, 15)

    def test_duration_tracking(self):
        """
        Test that the time spent in previous stages comes from the tracking history
        """
        lead = self.env["crm.lead"].search([("name", "=", "OU20 lead")])
        stages = self.env["crm.stage"].search([], order="sequence, id", limit=2)
        tracking = lead.duration_tracking
        self.assertEqual(tracking["s"], stages[1].id)
        self.assertAlmostEqual(tracking[str(stages[0].id)], 2 * 24 * 60, delta=5)
        changed = fields.Datetime.to_datetime(tracking["d"])
        self.assertAlmostEqual(
            changed, fields.Datetime.now() - timedelta(days=1), delta=timedelta(hours=2)
        )

    def test_menu_groups_v19_dropped(self):
        """
        Test that the technical group of v19 is removed from the stages menu and
        that a group added by hand stays
        """
        menu = self.env.ref("crm.menu_crm_lead_stage_act")
        self.assertNotIn(self.env.ref("base.group_no_one"), menu.group_ids)
        hand_added = self.env["res.groups"].search(
            [("name", "=", "OU20 hand-added crm menu group")]
        )
        self.assertTrue(hand_added)
        self.assertIn(hand_added, menu.group_ids)
