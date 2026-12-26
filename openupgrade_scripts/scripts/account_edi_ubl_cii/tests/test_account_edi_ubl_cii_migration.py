import json

from odoo.tests import TransactionCase

from odoo.addons.openupgrade_framework import openupgrade_test


@openupgrade_test
class TestAccountEdiUblCiiMigration(TransactionCase):
    def _partner(self, name):
        return self.env["res.partner"].search([("name", "=", f"OU20 routing {name}")])

    def test_routing(self):
        """
        Test that partners keep the Peppol identifier of v19, computed or entered
        """
        parameters = self.env["ir.config_parameter"].sudo()
        expected = json.loads(parameters.get_str("openupgrade_test.routing"))
        self.assertEqual(len(expected), 7)
        for name, (scheme, endpoint) in expected.items():
            partner = self.env["res.partner"].search([("name", "=", name)])
            self.assertEqual(
                partner.routing_identifier or "",
                f"{scheme}:{endpoint}" if endpoint else "",
                name,
            )
        gln = self._partner("gln")
        self.assertEqual(gln.routing_identifier, "0088:5412345000013")
        self.assertFalse(self._partner("nothing").routing_scheme)

    def test_company_registry(self):
        """
        Test that an endpoint from the company registry survives a new computation
        """
        for name, identifier in (
            ("registry", "0208:0246697724"),
            ("dutch", "0106:12345678"),
        ):
            partner = self._partner(name)
            self.assertEqual(partner.routing_identifier, identifier)
            partner._compute_routing_scheme_endpoint()
            self.assertEqual(partner.routing_identifier, identifier)

    def test_unece_code(self):
        """
        Test that the standard units have their code
        """
        self.assertEqual(self.env.ref("uom.product_uom_unit").unece_code, "C62")
        self.assertEqual(self.env.ref("uom.product_uom_hour").unece_code, "HUR")
