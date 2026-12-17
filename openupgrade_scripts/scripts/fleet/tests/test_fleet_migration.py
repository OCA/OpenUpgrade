from odoo.tests import TransactionCase

from odoo.addons.openupgrade_framework import openupgrade_test


@openupgrade_test
class TestFleetMigration(TransactionCase):
    def test_service_date(self):
        """
        Test that the service date is its start date and that service types stay
        shared between companies
        """
        service = self.env["fleet.vehicle.log.services"].search(
            [("description", "=", "OU20 service")]
        )
        self.assertEqual(str(service.date_from), "2025-03-04")
        self.assertFalse(service.service_type_id.company_id)

    def test_plan_to_change_vehicle(self):
        """
        Test that a plan to change the car or the bike is a plan to change the vehicle
        """
        vehicles = self.env["fleet.vehicle"].search(
            [("license_plate", "in", ["OU20-1", "OU20-2", "OU20-3"])],
            order="license_plate",
        )
        self.assertEqual(vehicles.mapped("plan_to_change_vehicle"), [True, True, False])

    def test_noupdate_changes(self):
        """
        Test that the noupdate changes are loaded
        """
        self.assertEqual(
            self.env.ref("fleet.mail_act_fleet_contract_to_renew").icon,
            "directions_car",
        )

    def test_menu_groups_v19_dropped(self):
        """
        Test that the technical group of v19 is removed from the configuration
        menus and that a group added by hand stays
        """
        menu = self.env.ref("fleet.fleet_vehicle_tag_menu")
        self.assertNotIn(self.env.ref("base.group_no_one"), menu.group_ids)
        self.assertIn(self.env.ref("fleet.fleet_group_manager"), menu.group_ids)
        hand_added = self.env["res.groups"].search(
            [("name", "=", "OU20 hand-added fleet menu group")]
        )
        self.assertTrue(hand_added)
        self.assertIn(hand_added, menu.group_ids)
