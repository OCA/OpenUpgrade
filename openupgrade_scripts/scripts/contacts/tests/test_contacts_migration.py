from odoo.tests import TransactionCase

from odoo.addons.openupgrade_framework import openupgrade_test


@openupgrade_test
class TestContactsMigration(TransactionCase):
    def test_menu_groups_v19_dropped(self):
        """
        Test that the employee group of v19 is removed from the contacts menu and
        that a group added by hand stays
        """
        menu = self.env.ref("contacts.menu_contacts")
        self.assertNotIn(self.env.ref("base.group_user"), menu.group_ids)
        self.assertIn(self.env.ref("base.group_user_regular"), menu.group_ids)
        hand_added = self.env["res.groups"].search(
            [("name", "=", "OU20 hand-added contacts menu group")]
        )
        self.assertTrue(hand_added, "test data missing")
        self.assertIn(hand_added, menu.group_ids)
