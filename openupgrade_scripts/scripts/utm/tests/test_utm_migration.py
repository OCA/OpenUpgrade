from odoo.tests import TransactionCase

from odoo.addons.openupgrade_framework import openupgrade_test


@openupgrade_test
class TestUtmMigration(TransactionCase):
    def test_unused_medium_deleted(self):
        """
        Test that an obsolete medium no record uses is deleted
        """
        self.assertFalse(
            self.env.ref("utm.utm_medium_television", raise_if_not_found=False)
        )

    def test_livechat_source_moved(self):
        """
        Test that the livechat source of crm_livechat is the livechat source of utm
        """
        source_id = (
            self.env["ir.config_parameter"]
            .sudo()
            .get_int("openupgrade_test_utm.livechat_source_id")
        )
        if not source_id:
            self.skipTest("crm_livechat was not installed")
        self.assertEqual(self.env.ref("utm.utm_source_livechat").id, source_id)

    def test_existing_names(self):
        """
        Test that existing sources and media with the names of new v20 records
        become these records, without copies "<name> [2]"
        """
        for xml_id, model, name in (
            ("utm.utm_source_google", "utm.source", "Google"),
            ("utm.utm_source_instagram", "utm.source", "Instagram"),
            ("utm.utm_medium_social_media", "utm.medium", "Social Media"),
        ):
            record_id = (
                self.env["ir.config_parameter"]
                .sudo()
                .get_int(f"openupgrade_test_utm.{name.lower().replace(' ', '_')}_id")
            )
            self.assertTrue(record_id, "test data missing")
            self.assertEqual(self.env.ref(xml_id).id, record_id)
            self.assertFalse(
                self.env[model].search_count([("name", "=like", f"{name} [%")])
            )

    def test_noupdate_changes(self):
        """
        Test that the noupdate changes are loaded
        """
        self.assertEqual(self.env.ref("utm.utm_source_mailing").name, "Mass Mailing")


@openupgrade_test
class TestUtmMigrationEnd(TransactionCase):
    """Checked once all modules are loaded (crm loads after utm)"""

    test_tags = {"openupgrade", "post_install"}

    def test_used_medium_kept(self):
        """
        Test that an obsolete medium still used by a record is kept
        """
        if "crm.lead" not in self.env:
            self.skipTest("crm is not installed")
        lead = self.env["crm.lead"].search([("name", "=", "OU20 lead from LinkedIn")])
        self.assertTrue(lead, "test data missing")
        medium = self.env.ref("utm.utm_medium_linkedin", raise_if_not_found=False)
        self.assertTrue(medium)
        self.assertEqual(lead.medium_id, medium)
