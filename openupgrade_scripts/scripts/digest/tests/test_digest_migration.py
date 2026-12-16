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
