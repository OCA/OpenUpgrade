from odoo.tests import TransactionCase

from odoo.addons.openupgrade_framework import openupgrade_test


@openupgrade_test
class TestMassMailingMigration(TransactionCase):
    def _mailing(self, subject):
        mailing = self.env["mailing.mailing"].search(
            [("subject", "=", subject), ("is_template", "=", False)]
        )
        self.assertEqual(len(mailing), 1, "test data missing")
        return mailing

    def test_action_model_changed(self):
        """
        Test that the former window action was replaced by the server action
        """
        action = self.env.ref("mass_mailing.mailing_list_merge_action")
        self.assertEqual(action._name, "ir.actions.server")
        self.assertEqual(
            self.env["ir.model.data"].search_count(
                [
                    ("module", "=", "mass_mailing"),
                    ("name", "=", "mailing_list_merge_action"),
                ]
            ),
            1,
        )

    def test_noupdate_changes(self):
        """
        Test that the noupdate changes are loaded: the last name comes before the
        country, as in the v20 contact form
        """
        view = self.env.ref("mass_mailing.mailing_contact_view_form_split_name")
        self.assertIn("country_id", view.arch)

    def test_favorite_and_filter(self):
        """
        Test that a favorite mailing is saved as template and keeps its filter
        """
        mailings = self.env["mailing.mailing"].search(
            [("subject", "=", "OU20 favorite mailing")]
        )
        self.assertEqual(len(mailings), 2)
        template = mailings.filtered("is_template")
        self.assertEqual(len(template), 1)
        self.assertIn("OU20 favorite body", template.body_arch)
        original = mailings - template
        self.assertEqual(original.mailing_filter_ids.name, "OU20 filter")

    def test_filter_with_changed_domain(self):
        """
        Test that a mailing whose domain differs from its filter's is not linked to
        the filter and keeps its domain
        """
        mailing = self._mailing("OU20 changed filter domain")
        self.assertFalse(mailing.mailing_filter_ids)
        self.assertEqual(mailing.mailing_domain, "[('id', '>', 1)]")

    def test_empty_favorite_skipped(self):
        """
        Test that a favorite without design is not saved as template
        """
        self.assertEqual(
            self.env["mailing.mailing"].search_count(
                [("subject", "=", "OU20 empty favorite")]
            ),
            1,
        )

    def test_contact_last_datetimes(self):
        """
        Test that the last open, click and reply of a contact come from its traces
        """
        contact = self.env["mailing.contact"].search(
            [("name", "=", "OU20 trace contact")]
        )
        self.assertTrue(contact, "test data missing")
        self.assertEqual(str(contact.last_opened_datetime), "2025-03-04 10:00:00")
        self.assertEqual(str(contact.last_clicked_datetime), "2025-03-02 10:00:00")
        self.assertEqual(str(contact.last_replied_datetime), "2025-03-04 10:00:00")


@openupgrade_test
class TestMassMailingMigrationEnd(TransactionCase):
    """Steps of the end-migration, checked once all modules are loaded"""

    test_tags = {"openupgrade", "post_install"}

    def _mailing(self, subject):
        mailing = self.env["mailing.mailing"].search(
            [("subject", "=", subject), ("is_template", "=", False)]
        )
        self.assertEqual(len(mailing), 1, "test data missing")
        return mailing

    def test_link_tracker_utm_reference(self):
        """
        Test that a link tracker of a mailing refers to the mailing
        """
        mailing = self._mailing("OU20 utm mailing")
        tracker = self.env["link.tracker"].search([("title", "=", "OU20 mailing link")])
        self.assertTrue(tracker, "test data missing")
        self.assertEqual(tracker.utm_reference, mailing)

    def test_lead_utm_reference(self):
        """
        Test that a lead of the own source of a v19 mailing refers to the mailing
        """
        if "crm.lead" not in self.env:
            self.skipTest("crm is not installed")
        mailing = self._mailing("OU20 utm mailing")
        lead = self.env["crm.lead"].search([("name", "=", "OU20 lead from mailing")])
        self.assertTrue(lead, "test data missing")
        self.assertEqual(lead.utm_reference, mailing)
