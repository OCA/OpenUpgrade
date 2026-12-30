from psycopg2 import sql

from odoo.tests import TransactionCase

from odoo.addons.openupgrade_framework import openupgrade_test


@openupgrade_test
class TestAccountMigration(TransactionCase):
    """Checked post install: the payment states of special cases are computed in
    the end-migration"""

    test_tags = {"openupgrade", "post_install"}

    def _module_installed(self, name):
        return bool(
            self.env["ir.module.module"].search_count(
                [("name", "=", name), ("state", "in", ("installed", "to upgrade"))]
            )
        )

    def test_stock_valuation_moved_from_stock_account(self):
        """
        Test that the inventory valuation closing action and cron of
        stock_account are reused by account instead of duplicated
        """
        stored = self.env["ir.config_parameter"].get_str(
            "openupgrade_test_account.stock_valuation_ids"
        )
        if not self._module_installed("stock_account"):
            self.skipTest("stock_account is not installed")
        self.assertTrue(stored, "test data of stock_account missing")
        action_id, cron_id = (int(x) for x in stored.split(","))
        action = self.env.ref("account.action_report_stock_valuation")
        cron = self.env.ref("account.ir_cron_post_stock_valuation")
        self.assertEqual(action.id, action_id)
        self.assertEqual(cron.id, cron_id)
        self.assertEqual(action.res_model, "account.stock.valuation.report")
        self.assertFalse(
            self.env.ref("stock_account.action_report_stock_valuation", False)
        )
        self.assertFalse(
            self.env.ref("stock_account.ir_cron_post_stock_valuation", False)
        )
        self.assertEqual(
            self.env["ir.cron"]
            .with_context(active_test=False)
            .search_count([("code", "ilike", "_cron_post_stock_valuation")]),
            1,
        )
        self.assertFalse(
            self.env["ir.model"].search(
                [("model", "=", "stock_account.stock.valuation.report")]
            )
        )
        self.assertFalse(
            self.env["ir.model.data"]
            .search(
                [
                    ("module", "=", "account"),
                    ("name", "=", "ir_cron_post_stock_valuation"),
                ]
            )
            .noupdate
        )

    _payment_states = {
        "OU20 open": "paid",
        "OU20 matched": "reconciled",
        "OU20 stale": "reconciled",
        "OU20 cash": "paid",
        "OU20 no move": "paid",
        "OU20 validated": "reconciled",
        "OU20 invoice paid": "reconciled",
        "OU20 unreconcilable": "paid",
        "OU20 no liquidity": "paid",
        "OU20 contact": "paid",
    }

    def _payments(self):
        # only the payments of these test data (other modules create OU20 payments too)
        payments = self.env["account.payment"].search(
            [("memo", "in", list(self._payment_states))]
        )
        self.assertEqual(
            set(payments.mapped("memo")),
            set(self._payment_states),
            "test data of the payments missing",
        )
        return {payment.memo: payment for payment in payments}

    def test_payment_state(self):
        """
        Test that the v19 payment states map to the v20 ones from the
        reconciliation: in_process -> paid, paid -> reconciled, cash -> paid,
        and that payments without a reconcilable liquidity line get the v20
        compute
        """
        payments = self._payments()
        for memo, state in self._payment_states.items():
            self.assertEqual(payments[memo].state, state, memo)
        self.assertFalse(
            self.env["account.payment"].search_count([("state", "=", "in_process")])
        )
        self.assertFalse(payments["OU20 no move"].is_matched)
        self.assertTrue(payments["OU20 validated"].is_matched)
        # v19 matched it at once, v20 waits for the bank
        self.assertFalse(payments["OU20 unreconcilable"].is_matched)

    def test_payment_commercial_partner(self):
        """Test that the commercial partner of a payment is filled"""
        payment = self._payments()["OU20 contact"]
        self.assertEqual(payment.partner_id.name, "OU20 payment contact")
        self.assertEqual(payment.commercial_partner_id.name, "OU20 payment company")

    def test_payment_state_matches_compute(self):
        """
        Test that the v20 compute gives the migrated state for the payments
        with a journal entry
        """
        payments = self.env["account.payment"].browse(
            p.id for p in self._payments().values() if p.move_id
        )
        before = {p.id: (p.state, p.is_matched, p.is_reconciled) for p in payments}
        fields = [payments._fields[f] for f in ("state", "is_matched", "is_reconciled")]
        for field in fields:
            self.env.add_to_compute(field, payments)
        payments._recompute_recordset()
        after = {p.id: (p.state, p.is_matched, p.is_reconciled) for p in payments}
        self.assertEqual(after, before)

    def test_review_state(self):
        """
        Test that checked maps to review_state: checked posted -> reviewed,
        unchecked posted -> todo, draft and cancelled -> no_review
        """
        moves = self.env["account.move"].search([("ref", "=like", "OU20 review %")])
        self.assertEqual(len(moves), 6, "test data of the review state missing")
        states = {move.ref: move.review_state for move in moves}
        self.assertEqual(
            states,
            {
                "OU20 review checked": "reviewed",
                "OU20 review todo": "todo",
                "OU20 review draft": "no_review",
                "OU20 review cancel": "no_review",
                "OU20 review null": "todo",
                "OU20 review draft checked": "no_review",
            },
        )

    def test_amount_residual_of_unreconcilable_items(self):
        """
        Test that items on accounts without reconciliation carry their
        balance minus their partial reconciliations as residual amount, as
        v20 computes it
        """
        self.env.cr.execute(
            """
            SELECT count(*), count(*) FILTER (WHERE aml.amount_residual = aml.balance
                AND aml.amount_residual_currency = aml.amount_currency)
            FROM account_move_line aml
            JOIN account_account acc ON acc.id = aml.account_id
            WHERE acc.reconcile IS NOT TRUE
                AND acc.account_type NOT IN ('asset_cash', 'liability_credit_card')
                AND NOT EXISTS (
                    SELECT 1 FROM account_partial_reconcile apr
                    WHERE aml.id IN (apr.debit_move_id, apr.credit_move_id)
                )
            """
        )
        total, correct = self.env.cr.fetchone()
        self.assertTrue(total)
        self.assertEqual(correct, total)
        line = self.env["account.move.line"].search(
            [("move_id.ref", "=", "OU20 review checked"), ("debit", ">", 0)]
        )
        self.assertEqual(line.amount_residual, 40.0)
        self.assertFalse(line.reconciled)
        lines = (
            self.env["account.move.line"]
            .search(
                [("move_id.ref", "in", ("OU20 partial debit", "OU20 partial credit"))]
            )
            .filtered(lambda line: line.account_id.name == "OU20 partially reconciled")
        )
        self.assertEqual(
            len(lines), 2, "test data of the partial reconciliation missing"
        )
        residual = {
            line.move_id.ref: (line.amount_residual, line.reconciled) for line in lines
        }
        self.assertEqual(
            residual,
            {"OU20 partial debit": (40.0, False), "OU20 partial credit": (0.0, True)},
        )

    def test_deductible_percentage(self):
        """Test that the deductibility becomes a share of 1"""
        bill = self.env["account.move"].search([("ref", "=", "OU20 deductible")])
        self.assertTrue(bill, "test data of the deductibility missing")
        line = bill.invoice_line_ids.filtered(
            lambda line: line.name == "OU20 half deductible"
        )
        self.assertEqual(line.deductible_percentage, 0.5)
        self.env.cr.execute(
            "SELECT count(*) FROM account_move_line WHERE deductible_percentage IS NULL"
        )
        self.assertFalse(self.env.cr.fetchone()[0])

    def test_document_tax_mode(self):
        """
        Test that every invoice has the document tax mode of its company,
        also a company with prices including taxes
        """
        self.env.cr.execute(
            """
            SELECT count(*)
            FROM account_move am
            JOIN res_company rc ON rc.id = am.company_id
            WHERE am.move_type != 'entry'
                AND am.document_tax_mode IS DISTINCT FROM rc.account_price_include
            """
        )
        self.assertFalse(self.env.cr.fetchone()[0])
        stored = self.env["ir.config_parameter"].get_str(
            "openupgrade_test_account.tax_included_invoice"
        )
        if not stored:
            self.skipTest("no company with prices including taxes in the test data")
        invoice = self.env["account.move"].browse(int(stored))
        self.assertEqual(invoice.document_tax_mode, "tax_included")

    def test_global_location_number(self):
        """Test that the GLN moved to the additional identifiers"""
        partner = self.env["res.partner"].search([("name", "=", "OU20 GLN partner")])
        if not partner:
            self.skipTest("account_add_gln was not installed in v19")
        self.assertEqual(partner.global_location_number, "4000001000005")
        self.assertEqual(partner.additional_identifiers.get("EAN_GLN"), "4000001000005")

    def test_journal_groups(self):
        """
        Test that each ledger includes the journal only the other ledger
        excluded, and that ledgers of the same name are merged
        """
        Journal = self.env["account.journal"].with_context(active_test=False)
        journal_a = Journal.search([("code", "=", "OU2I")])
        journal_b = Journal.search([("code", "=", "OU2L")])
        groups = self.env["account.journal.group"].search(
            [("name", "=like", "OU20 ledger %")]
        )
        self.assertEqual(
            sorted(groups.mapped("name")), ["OU20 ledger A", "OU20 ledger B"]
        )
        ledger_a = groups.filtered(lambda g: g.name == "OU20 ledger A")
        ledger_b = groups.filtered(lambda g: g.name == "OU20 ledger B")
        journal_c = Journal.search([("code", "=", "OU2X")])
        self.assertEqual(journal_a.journal_group_id, ledger_a)
        self.assertEqual(journal_b.journal_group_id, ledger_b)
        self.assertEqual(journal_c.journal_group_id.name, "Excluded from v19 ledgers")
        self.assertFalse(
            Journal.search_count(
                [
                    ("journal_group_id", "!=", False),
                    ("id", "not in", (journal_a | journal_b | journal_c).ids),
                ]
            )
        )

    def test_company_income_account(self):
        """
        Test that a company income account without ir.default (v19 kept both
        in sync) is still the company's income account
        """
        stored = self.env["ir.config_parameter"].get_str(
            "openupgrade_test_account.income_account"
        )
        self.assertTrue(stored, "test data of the company income account missing")
        company_id, account_id = (int(x) for x in stored.split(","))
        company = self.env["res.company"].browse(company_id)
        self.assertEqual(company.income_account_id.id, account_id)

    def test_company_category_defaults_unique(self):
        """
        Test that the post-migration adds no second company default where a
        company already had one (v19 kept them in sync with the company)
        """
        self.env.cr.execute(
            """
            SELECT imf.name, d.company_id, count(*)
            FROM ir_default d
            JOIN ir_model_fields imf ON imf.id = d.field_id
            WHERE imf.model = 'product.category'
                AND d.company_id IS NOT NULL
                AND d.user_id IS NULL
                AND d.condition IS NULL
            GROUP BY imf.name, d.company_id
            HAVING count(*) > 1
            """
        )
        self.assertFalse(self.env.cr.fetchall())

    def test_report_active_and_foldability(self):
        """
        Test that an archived report stays archived and that a foldable line
        stays foldable
        """
        report = (
            self.env["account.report"]
            .with_context(active_test=False)
            .search([("name", "=", "OU20 archived report")])
        )
        self.assertTrue(report, "test data of the report missing")
        self.assertFalse(report.active)
        lines = {line.name: line.foldability for line in report.line_ids}
        self.assertEqual(lines["OU20 foldable line"], "foldable")
        self.assertNotEqual(lines["OU20 plain line"], "foldable")

    def test_report_column_without_report(self):
        """Test that columns without report are deleted, the others stay"""
        Column = self.env["account.report.column"]
        self.assertFalse(Column.search([("name", "=", "OU20 orphan column")]))
        self.assertTrue(Column.search([("name", "=", "OU20 kept column")]))

    def test_quick_edit_mode(self):
        """
        Test that quick encoding and the editable document sequence stay on
        where v19 had a mode, and stay off elsewhere
        """
        Company = self.env["res.company"].with_context(active_test=False)
        companies = Company.search([("quick_edit_mode", "=", "in_invoices")])
        self.assertTrue(companies, "test data of the quick encoding missing")
        self.assertTrue(all(companies.mapped("quick_edit_mode_enabled")))
        self.assertTrue(all(companies.mapped("document_sequence_editable")))
        others = Company.search([("quick_edit_mode", "=", False)])
        self.assertFalse(any(others.mapped("document_sequence_editable")))

    def test_company_fifo_default(self):
        """
        Test that a FIFO costing kept only on the company gets its ir.default
        without the account post-migration checking the selection
        """
        stored = self.env["ir.config_parameter"].get_str(
            "openupgrade_test_account.fifo_company"
        )
        if not self._module_installed("stock_account"):
            self.skipTest("stock_account is not installed")
        self.assertTrue(stored, "test data of the FIFO company missing")
        self.env.cr.execute(
            """
            SELECT d.json_value FROM ir_default d
            JOIN ir_model_fields imf ON imf.id = d.field_id
            WHERE imf.model = 'product.category'
                AND imf.name = 'property_cost_method'
                AND d.company_id = %s
            """,
            (int(stored),),
        )
        self.assertEqual(self.env.cr.fetchall(), [('"fifo"',)])

    def test_noupdate_mail_template(self):
        """
        Test that the changed payment receipt is loaded and its translated
        subject reset
        """
        template = self.env.ref("account.mail_template_data_payment_receipt")
        self.assertIn(
            "payment_receipt_title", template.with_context(lang="en_US").subject
        )
        lang = self.env["ir.config_parameter"].get_str(
            "openupgrade_test_account.translated_lang"
        )
        if not lang:
            self.skipTest("no second language in the test data")
        self.assertNotEqual(
            template.with_context(lang=lang).subject, "OU20 translated subject"
        )

    def test_account_groups(self):
        """
        Test that account groups become archived parent accounts of the accounts
        of their prefixes, in the company of the group
        """
        Account = self.env["account.account"].with_context(active_test=False)

        def account(name):
            records = Account.search([("name", "=", name)])
            self.assertEqual(len(records), 1, f"test data {name} missing")
            return records.with_company(records.company_ids[:1])

        group_21 = account("OU20 group OU21")
        group_211 = account("OU20 group OU211-OU213")
        group_2150 = account("OU20 group OU2150")
        group_other = account("OU20 group OU21 other company")
        company = group_21.company_ids
        self.assertEqual(len(company), 1)
        self.assertNotEqual(group_other.company_ids, company)
        for group, code, parent, account_type in (
            (group_21, "OU21", Account, "income"),
            (group_211, "OU211-OU213", group_21, "expense"),
            # the code is the one of an account
            (group_2150, False, group_21, "income"),
            (group_other, "OU21", Account, "asset_current"),
        ):
            self.assertFalse(group.active)
            self.assertEqual(group.code, code)
            self.assertEqual(group.parent_id, parent)
            self.assertEqual(group.account_type, account_type)
        self.assertFalse(Account.search([("name", "=", "OU20 group OU29")]))
        for code, parent in (
            ("OU2101", group_21),
            ("OU2120", group_211),
            ("OU2150", group_2150),
            ("OU21501", group_2150),
            ("OU2201", Account),
            ("OU2160", group_other),
        ):
            grouped = account(f"OU20 grouped {code}")
            self.assertTrue(grouped.active)
            self.assertEqual(grouped.code, code)
            self.assertEqual(grouped.parent_id, parent)
        grouped = account("OU20 grouped OU2120")
        self.assertEqual(
            grouped.parent_path, f"{group_21.id}/{group_211.id}/{grouped.id}/"
        )
        self.assertEqual(self.env.ref("account.ou20_account_group_OU21"), group_21)


@openupgrade_test
class TestAccountMigrationEnd(TransactionCase):
    """Steps of the end-migration, checked once all modules are loaded"""

    test_tags = {"openupgrade", "post_install"}

    def test_vies_installed(self):
        """
        Test that the VIES validation of v19 (base_vat) is installed in v20 where a
        company has it on
        """
        if not self.env["res.company"].search(
            [("name", "=", "OU20 VIES company"), ("vat_check_vies", "=", True)]
        ):
            self.skipTest("base_vat was not installed in v19")
        module = self.env["ir.module.module"].search(
            [("name", "=", "l10n_eu_account_vies")]
        )
        self.assertEqual(module.state, "installed")

    def test_latam_country_group(self):
        """
        Test that the obsolete LATAM country group is deleted unless a record
        uses it
        """
        stored = self.env["ir.config_parameter"].get_str(
            "openupgrade_test_account.latam_group"
        )
        if not stored:
            self.skipTest("l10n_latam_base was not installed in v19")
        group = self.env["res.country.group"].browse(int(stored)).exists()
        # used: any column with a foreign key to res_country_group refers to it
        self.env.cr.execute(
            """
            SELECT cls.relname, att.attname
            FROM pg_constraint con
            JOIN pg_class cls ON cls.oid = con.conrelid
            JOIN pg_attribute att
                ON att.attrelid = con.conrelid AND att.attnum = ANY(con.conkey)
            WHERE con.contype = 'f' AND con.confrelid = 'res_country_group'::regclass
            """
        )
        used = False
        for table, column in self.env.cr.fetchall():
            self.env.cr.execute(
                sql.SQL("SELECT 1 FROM {} WHERE {} = %s LIMIT 1").format(
                    sql.Identifier(table), sql.Identifier(column)
                ),
                (int(stored),),
            )
            used = used or bool(self.env.cr.fetchone())
        if used:
            self.assertTrue(group)
        else:
            self.assertFalse(group)

    def test_outdated_translations_deleted(self):
        """
        Test that the outdated translations of the texts changed by the noupdate
        changes are gone (the module's v20 translations are loaded after the
        migration script)
        """
        self.env.flush_all()
        for xml_id in ("account.email_template_mail_gateway_failed",):
            self.env.cr.execute(
                "SELECT arch_db->>'fr_FR' FROM ir_ui_view WHERE id=%s",
                (self.env.ref(xml_id).id,),
            )
            self.assertNotIn("OU20 translation", self.env.cr.fetchone()[0] or "")

    def test_reconcile_model_leftover_columns(self):
        """
        Test that the values of columns left over from v18 do not come back
        """
        model = self.env["account.reconcile.model"].search(
            [("name", "=", "OU20 left over")]
        )
        self.assertEqual(model.matching_order, "old_first")
        self.assertEqual(model.payment_tolerance_type, "percentage")
        self.assertEqual(model.rule_type, "reco_model")
