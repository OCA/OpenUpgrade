from odoo.tests import TransactionCase

from odoo.addons.openupgrade_framework import openupgrade_test


@openupgrade_test
class TestDigestMigration(TransactionCase):
    def test_noupdate_changes(self):
        """
        Test that the noupdate changes are loaded: the digest template shows the
        KPI tips of v20
        """
        self.assertIn("kpi_tip", self.env.ref("digest.digest_mail_main").arch)

    def test_outdated_translation_deleted(self):
        """
        Test that the outdated translation of a changed template is gone (the
        module's v20 translations are loaded after the migration script)
        """
        view = self.env.ref("digest.digest_mail_main")
        self.env.flush_all()
        self.env.cr.execute(
            "SELECT arch_db->>'fr_FR' FROM ir_ui_view WHERE id=%s", (view.id,)
        )
        self.assertNotIn("OU20 translation", self.env.cr.fetchone()[0] or "")
