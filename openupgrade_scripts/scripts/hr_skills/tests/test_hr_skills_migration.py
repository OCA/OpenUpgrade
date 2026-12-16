from odoo.tests import TransactionCase

from odoo.addons.openupgrade_framework import openupgrade_test


@openupgrade_test
class TestHrSkillsMigration(TransactionCase):
    def test_obsolete_activity_type(self):
        """
        Test that the activity type removed from the v20 data is deleted and its
        open activities become to-dos, as deleting an activity type does
        """
        self.assertFalse(
            self.env.ref(
                "hr_skills.mail_activity_data_upload_certification",
                raise_if_not_found=False,
            )
        )
        employee = self.env["hr.employee"].search(
            [("name", "=", "OU20 certification employee")]
        )
        self.assertEqual(len(employee), 1, "test data missing")
        activity = self.env["mail.activity"].search(
            [("res_model", "=", "hr.employee"), ("res_id", "=", employee.id)]
        )
        self.assertEqual(len(activity), 1)
        self.assertEqual(
            activity.activity_type_id, self.env.ref("mail.mail_activity_data_todo")
        )
