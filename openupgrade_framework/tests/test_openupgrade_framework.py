import json

from odoo import fields
from odoo.tests.common import TransactionCase
from odoo.tools import SQL
from odoo.tools.misc import mute_logger

from odoo.addons.base.models.ir_model import MODULE_UNINSTALL_FLAG


class TestOpenupgradeFramework(TransactionCase):
    def test_01_delete_undeletable_record(self):
        """
        Test that Odoo doesn't crash when deleting records that can't be deleted
        during module upgrade
        """
        with (
            mute_logger("odoo.sql_db"),
            self.assertLogs(
                "odoo.addons.openupgrade_framework.odoo_patch.odoo.orm.models"
            ),
        ):
            self.env.ref("base.partner_admin").with_context(
                **{MODULE_UNINSTALL_FLAG: True}
            ).unlink()

    def test_02_invalid_view(self):
        """
        Test that we patch away fatal view errors and log the problem
        """
        base_view = self.env["ir.ui.view"].create(
            {
                "model": "res.partner",
                "arch": '<form><field name="nonexisting_field" /></form>',
            }
        )
        inherited_view1 = self.env["ir.ui.view"].create(
            {
                "model": "res.partner",
                "inherit_id": base_view.id,
                "arch": '<field name="nonexisting_field2" position="replace" />',
            }
        )
        inherited_view2 = inherited_view1.copy()
        with self.assertLogs(
            "odoo.addons.openupgrade_framework.odoo_patch.odoo.addons.base.models.ir_ui_view",
        ):
            (inherited_view1 + inherited_view2)._get_combined_archs()

    def test_03_update_list(self):
        """
        Test that updating the module list marks uninstalled auto_install modules as
        to install if it's not a localization or country specific with a country not
        in use
        """
        IrModuleModule = self.env["ir.module.module"]
        self.env.company.country_id = self.env.ref("base.be")
        base = IrModuleModule.create(
            {
                "name": "openupgrade_framework_test_base",
                "state": "installed",
            }
        )
        auto_install = IrModuleModule.create(
            {
                "name": "openupgrade_framework_test_auto_install",
                "state": "uninstalled",
                "auto_install": "true",
                "dependencies_id": [
                    fields.Command.create({"name": base.name}),
                ],
            }
        )
        auto_install_country_specific = IrModuleModule.create(
            {
                "name": "l10n_openupgrade_framework_auto_install_country_specific",
                "state": "uninstalled",
                "auto_install": "true",
                "dependencies_id": [
                    fields.Command.create({"name": base.name}),
                ],
                "country_ids": [fields.Command.link(self.env.company.country_id.id)],
            }
        )
        unused_countries = (
            self.env["res.country"].search([])
            - self.env["res.company"].search([]).country_id
        )
        auto_install_country_specific2 = IrModuleModule.create(
            {
                "name": "l10n_openupgrade_framework_auto_install_country_specific2",
                "state": "uninstalled",
                "auto_install": "true",
                "dependencies_id": [
                    fields.Command.create({"name": base.name}),
                ],
                "country_ids": [fields.Command.link(unused_countries[:1].id)],
            }
        )
        auto_install_with_trigger_dependency = IrModuleModule.create(
            {
                "name": "openupgrade_framework_auto_install_with_trigger_dependency",
                "state": "uninstalled",
                "dependencies_id": [
                    fields.Command.create({"name": base.name}),
                ],
            }
        )
        auto_install_with_trigger = IrModuleModule.create(
            {
                "name": "openupgrade_framework_auto_install_with_trigger",
                "state": "uninstalled",
                "auto_install": "true",
                "dependencies_id": [
                    fields.Command.create({"name": base.name}),
                    fields.Command.create(
                        {
                            "name": auto_install_with_trigger_dependency.name,
                            "auto_install_required": False,
                        }
                    ),
                ],
            }
        )
        with mute_logger("odoo.modules.module"):
            self.env["ir.module.module"].update_list()
        self.assertEqual(auto_install.state, "to install")
        self.assertEqual(auto_install_country_specific.state, "to install")
        self.assertEqual(auto_install_country_specific2.state, "uninstalled")
        self.assertEqual(auto_install_with_trigger.state, "to install")
        self.assertEqual(auto_install_with_trigger_dependency.state, "to install")

    def test_04_validate_custom_views(self):
        """
        Test that invalid custom views cause a log entry in _validate_custom_views
        """
        IrUiView = self.env["ir.ui.view"]
        view1 = IrUiView.create(
            {
                "model": "res.partner",
                "arch": '<form><field name="invalid1" /></form>',
            }
        )
        view2 = IrUiView.create(
            {
                "model": "res.partner",
                "type": "form",
                "arch": "<form/>",
            }
        )
        # inject invalid xml to provoke an exception not already squelched by
        # _raise_view_error
        self.env.cr.execute(
            SQL(
                "UPDATE ir_ui_view SET arch_db=%s WHERE id=%s",
                json.dumps({"en_US": "<invalid xml"}),
                view2.id,
            )
        )
        view2.invalidate_recordset(["arch", "arch_db"])
        with self.assertLogs(
            "odoo.addons.openupgrade_framework.odoo_patch.odoo.addons.base.models.ir_ui_view",
        ) as logs:
            IrUiView._validate_custom_views("res.partner")
        self.assertTrue(
            any(
                f"view {view1.id} for model res.partner" in output
                for output in logs.output
            )
        )
        self.assertTrue(
            any(
                f"view {view2.id} for model res.partner" in output
                for output in logs.output
            )
        )
