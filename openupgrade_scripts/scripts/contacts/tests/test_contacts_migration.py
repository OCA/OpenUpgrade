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

    def test_city_menu_moved(self):
        """
        Test that the city menu of base_address_extended is the city menu of
        contacts
        """
        menu_id = (
            self.env["ir.config_parameter"]
            .sudo()
            .get_int("openupgrade_test_contacts.city_menu_id")
        )
        if not menu_id:
            self.skipTest("base_address_extended was not installed")
        self.assertEqual(self.env.ref("contacts.menu_res_city").id, menu_id)
