from odoo.tests import TransactionCase

from odoo.addons.openupgrade_framework import openupgrade_test


@openupgrade_test
class TestHrVersionMigration(TransactionCase):
    def _get_versions(self, employee_name):
        return (
            self.env["hr.version"]
            .with_context(active_test=False)
            .search([("employee_id.name", "=", employee_name)], order="date_version")
        )

    def test_contract_without_employee(self):
        """
        Test that a contract without employee does not prevent the creation of
        versions for employees without contract, and is kept as a template
        """
        template = self.env["hr.version"].search(
            [("name", "=", "OU hr version contract without employee")]
        )
        self.assertEqual(len(template), 1)
        self.assertFalse(template.employee_id)
        self.assertTrue(
            self._get_versions("OU hr version employee without contract"),
        )

    def test_version_without_contract(self):
        """
        Test that employees without contract get an active current version that
        does not look like a contract, even if the employee is archived
        """
        for name in (
            "OU hr version employee without contract",
            "OU hr version archived employee without contract",
        ):
            version = self._get_versions(name)
            self.assertEqual(len(version), 1)
            self.assertTrue(version.active)
            self.assertTrue(version.date_version)
            self.assertFalse(version.contract_date_start)
            self.assertFalse(version.is_in_contract)
            self.assertEqual(version.employee_id.current_version_id, version)

    def test_contract_history(self):
        """
        Test that the values of the contracts are kept, except for the
        department and job of the current version, which are the employee's
        """
        past, current = self._get_versions("OU hr version employee with contracts")
        self.assertEqual(past.name, "OU hr version past contract")
        self.assertEqual(past.department_id.name, "OU hr version old department")
        self.assertEqual(past.job_id.name, "OU hr version old job")
        self.assertEqual(current.name, "OU hr version current contract")
        self.assertEqual(current.department_id.name, "OU hr version new department")
        self.assertEqual(current.job_id.name, "OU hr version new job")
        self.assertEqual(current.employee_id.current_version_id, current)

    def test_archived_version(self):
        """
        Test that an archived version is never the current version, and that the
        active one gets the department and job of the employee
        """
        active, archived = self._get_versions(
            "OU hr version employee with archived contract"
        )
        self.assertFalse(archived.active)
        self.assertEqual(archived.department_id.name, "OU hr version old department")
        self.assertTrue(active.active)
        self.assertEqual(active.department_id.name, "OU hr version new department")
        self.assertEqual(active.job_id.name, "OU hr version new job")
        self.assertEqual(active.employee_id.current_version_id, active)
