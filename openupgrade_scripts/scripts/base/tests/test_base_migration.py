from odoo.tests import TransactionCase, tagged

from odoo.addons.openupgrade_framework import openupgrade_test


@openupgrade_test
class TestBaseMigration(TransactionCase):
    def test_server_action_child_ids(self):
        """
        Test that server action children are migrated correctly
        """
        action1 = self.env["ir.actions.server"].search(
            [("name", "=", "test server action 1")]
        )
        self.assertTrue(action1)
        self.assertItemsEqual(
            action1.child_ids.mapped("name"), ("child action 1", "child action 2")
        )
        action2 = self.env["ir.actions.server"].search(
            [("name", "=", "test server action 2")]
        )
        self.assertTrue(action2)
        self.assertItemsEqual(
            action2.child_ids.mapped("name"),
            ("child action 1", "child action 2", "child action 3"),
        )


@tagged("-at_install", "post_install")
@openupgrade_test
class TestBaseMigrationPost(TransactionCase):
    def test_server_action_shared_child(self):
        """
        Test that a child action with several parents is duplicated for each
        parent, with the fields and many2many of modules loaded after base
        """
        Action = self.env["ir.actions.server"]
        parents = Action.search([("name", "like", "shared child parent %")])
        self.assertEqual(len(parents), 2)
        children = parents.child_ids
        self.assertEqual(len(children), 4)
        for parent in parents:
            activity = parent.child_ids.filtered(
                lambda action: action.name == "shared child action"
            )
            self.assertEqual(len(activity), 1)
            self.assertEqual(
                activity.activity_type_id, self.env.ref("mail.mail_activity_data_todo")
            )
            self.assertEqual(activity.activity_summary, "shared child summary")
            self.assertEqual(activity.group_ids, self.env.ref("base.group_system"))
            followers = parent.child_ids.filtered(
                lambda action: action.name == "shared follower child action"
            )
            self.assertEqual(len(followers), 1)
            self.assertEqual(followers.partner_ids, self.env.ref("base.partner_admin"))
        self.assertEqual(len(children.filtered("activity_type_id")), 2)
