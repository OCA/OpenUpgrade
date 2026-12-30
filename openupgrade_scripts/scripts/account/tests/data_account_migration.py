import logging

from odoo import Command, fields

env = locals().get("env")
_logger = logging.getLogger("openupgrade.tests")
Param = env["ir.config_parameter"]
# remember the v19 records of stock_account that move to account in v20
action = env.ref("stock_account.action_report_stock_valuation", False)
cron = env.ref("stock_account.ir_cron_post_stock_valuation", False)
if action and cron:
    Param.set_param(
        "openupgrade_test_account.stock_valuation_ids",
        f"{action.id},{cron.id}",
    )

Payment = env["account.payment"]
if not Payment.search([("memo", "=", "OU20 stale")]):
    company = env.company
    Account = env["account.account"]
    Journal = env["account.journal"]
    Move = env["account.move"]
    partner = env["res.partner"].create({"name": "OU20 payment partner"})
    outstanding = Account.create(
        {
            "code": "OU2001",
            "name": "OU20 outstanding receipts",
            "account_type": "asset_current",
            "reconcile": True,
        }
    )
    expense = Account.create(
        {"code": "OU2002", "name": "OU20 expense", "account_type": "expense"}
    )
    income = Account.create(
        {"code": "OU2003", "name": "OU20 income", "account_type": "income"}
    )
    # an outstanding account without reconciliation
    unreconcilable = Account.create(
        {
            "code": "OU2004",
            "name": "OU20 outstanding without reconciliation",
            "account_type": "asset_current",
        }
    )
    bank = Journal.create({"name": "OU20 Bank", "code": "OU2B", "type": "bank"})
    bank_line = bank.inbound_payment_method_line_ids[:1]
    bank_line.payment_account_id = outstanding
    bank_nr = Journal.create(
        {"name": "OU20 Bank without reconciliation", "code": "OU2N", "type": "bank"}
    )
    bank_nr_line = bank_nr.inbound_payment_method_line_ids[:1]
    bank_nr_line.payment_account_id = unreconcilable
    cash = Journal.create({"name": "OU20 Cash", "code": "OU2C", "type": "cash"})
    cash_line = cash.inbound_payment_method_line_ids[:1]
    cash_line.payment_account_id = cash.default_account_id
    misc = Journal.create({"name": "OU20 Misc", "code": "OU2M", "type": "general"})

    def payment(memo, journal=bank, line=bank_line, post=True, pay_partner=partner):
        pay = Payment.create(
            {
                "payment_type": "inbound",
                "partner_type": "customer",
                "partner_id": pay_partner.id,
                "amount": 100.0,
                "journal_id": journal.id,
                "payment_method_line_id": line.id,
                "memo": memo,
            }
        )
        if post:
            pay.action_post()
        return pay

    def match(pay):
        """Match the payment with the bank like a statement would"""
        entry = Move.create(
            {
                "move_type": "entry",
                "journal_id": misc.id,
                "line_ids": [
                    Command.create(
                        {"account_id": outstanding.id, "credit": 100.0, "name": "OU20"}
                    ),
                    Command.create(
                        {
                            "account_id": bank.default_account_id.id,
                            "debit": 100.0,
                            "name": "OU20",
                        }
                    ),
                ],
            }
        )
        entry.action_post()
        (pay.move_id.line_ids + entry.line_ids).filtered(
            lambda line: line.account_id == outstanding
        ).reconcile()

    payment("OU20 open")
    match(payment("OU20 matched"))
    stale = payment("OU20 stale")
    match(stale)
    payment("OU20 cash", cash, cash_line)
    # without outstanding account there is no journal entry (only Community
    # forces one), before and after the validation
    no_move = payment("OU20 no move", post=False)
    validated = payment("OU20 validated", post=False)
    unreconcilable_pay = payment("OU20 unreconcilable", bank_nr, bank_nr_line)
    no_liquidity = payment("OU20 no liquidity")
    # a payment to a contact of a company
    company_partner = env["res.partner"].create(
        {"name": "OU20 payment company", "is_company": True}
    )
    contact = env["res.partner"].create(
        {"name": "OU20 payment contact", "parent_id": company_partner.id}
    )
    payment("OU20 contact", pay_partner=contact)
    invoice = Move.create(
        {
            "move_type": "out_invoice",
            "partner_id": partner.id,
            "invoice_line_ids": [
                Command.create(
                    {
                        "name": "OU20",
                        "quantity": 1,
                        "price_unit": 100.0,
                        "account_id": income.id,
                        "tax_ids": [Command.clear()],
                    }
                )
            ],
        }
    )
    invoice.action_post()
    paid = (
        env["account.payment.register"]
        .with_context(active_model="account.move", active_ids=invoice.ids)
        .create({"journal_id": bank.id, "payment_method_line_id": bank_line.id})
        ._create_payments()
    )
    paid.memo = "OU20 invoice paid"
    env.flush_all()
    # a v19 state the compute did not update
    env.cr.execute(
        "UPDATE account_payment SET state = 'in_process' WHERE id = %s", (stale.id,)
    )
    env.cr.execute(
        """
        UPDATE account_payment
        SET outstanding_account_id = NULL,
            state = CASE WHEN id = %s THEN 'paid' ELSE 'in_process' END,
            is_matched = (id = %s)
        WHERE id IN %s
        """,
        (validated.id, validated.id, (no_move.id, validated.id)),
    )
    # v19 sets a payment paid at once when no liquidity account allows
    # reconciliation, and keeps the residual of such items at 0
    env.cr.execute(
        "UPDATE account_payment SET state = 'paid', is_matched = TRUE WHERE id = %s",
        (unreconcilable_pay.id,),
    )
    env.cr.execute(
        """
        UPDATE account_move_line
        SET amount_residual = 0, amount_residual_currency = 0, reconciled = FALSE
        WHERE move_id = %s AND account_id = %s
        """,
        (unreconcilable_pay.move_id.id, unreconcilable.id),
    )
    # a payment whose liquidity line was moved to another account, validated
    env.cr.execute(
        """
        UPDATE account_move_line
        SET account_id = %s, amount_residual = 0, amount_residual_currency = 0,
            reconciled = FALSE
        WHERE move_id = %s AND account_id = %s
        """,
        (expense.id, no_liquidity.move_id.id, outstanding.id),
    )
    env.cr.execute(
        "UPDATE account_payment SET state = 'paid' WHERE id = %s", (no_liquidity.id,)
    )
    env.invalidate_all()

    # review state (checked)
    def entry(ref, post=True, debit=expense, credit=income, amount=40.0):
        move = Move.create(
            {
                "move_type": "entry",
                "journal_id": misc.id,
                "ref": ref,
                "line_ids": [
                    Command.create(
                        {"account_id": debit.id, "debit": amount, "name": "OU20"}
                    ),
                    Command.create(
                        {"account_id": credit.id, "credit": amount, "name": "OU20"}
                    ),
                ],
            }
        )
        if post:
            move.action_post()
        return move

    entry("OU20 review checked")
    entry("OU20 review todo").checked = False
    entry("OU20 review draft", post=False)
    cancelled = entry("OU20 review cancel")
    cancelled.button_draft()
    cancelled.button_cancel()
    no_value = entry("OU20 review null")
    draft_checked = entry("OU20 review draft checked", post=False)
    env.flush_all()
    env.cr.execute(
        "UPDATE account_move SET checked = NULL WHERE id = %s", (no_value.id,)
    )
    env.cr.execute(
        "UPDATE account_move SET checked = TRUE WHERE id = %s", (draft_checked.id,)
    )

    # a partial reconciliation on an account that no longer allows
    # reconciliation (v19 kept residual 0 on such items)
    partial_account = Account.create(
        {
            "code": "OU2005",
            "name": "OU20 partially reconciled",
            "account_type": "asset_current",
            "reconcile": True,
        }
    )
    partial_debit = entry("OU20 partial debit", debit=partial_account, amount=100.0)
    partial_credit = entry(
        "OU20 partial credit", debit=expense, credit=partial_account, amount=60.0
    )
    (partial_debit.line_ids + partial_credit.line_ids).filtered(
        lambda line: line.account_id == partial_account
    ).reconcile()
    env.flush_all()
    env.cr.execute(
        "UPDATE account_account SET reconcile = FALSE WHERE id = %s",
        (partial_account.id,),
    )
    env.cr.execute(
        """
        UPDATE account_move_line
        SET amount_residual = 0, amount_residual_currency = 0, reconciled = FALSE
        WHERE account_id = %s
        """,
        (partial_account.id,),
    )
    env.invalidate_all()

    # deductibility of a vendor bill line
    Move.create(
        {
            "move_type": "in_invoice",
            "partner_id": partner.id,
            "ref": "OU20 deductible",
            "invoice_date": fields.Date.today(),
            "invoice_line_ids": [
                Command.create(
                    {
                        "name": "OU20 half deductible",
                        "quantity": 1,
                        "price_unit": 100.0,
                        "account_id": expense.id,
                        "tax_ids": [Command.clear()],
                        "deductible_amount": 50.0,
                    }
                )
            ],
        }
    )

    # global location number of account_add_gln
    if "global_location_number" in env["res.partner"]._fields:
        env["res.partner"].create(
            {"name": "OU20 GLN partner", "global_location_number": "4000001000005"}
        )

    # ledger groups: each excludes the journal of the other one
    journal_a = Journal.create({"name": "OU20 IFRS", "code": "OU2I", "type": "general"})
    journal_b = Journal.create(
        {"name": "OU20 Local", "code": "OU2L", "type": "general"}
    )
    # a journal that both ledgers exclude
    journal_c = Journal.create(
        {"name": "OU20 Other", "code": "OU2X", "type": "general"}
    )
    JournalGroup = env["account.journal.group"]
    JournalGroup.create(
        {
            "name": "OU20 ledger A",
            "excluded_journal_ids": [Command.set((journal_b | journal_c).ids)],
        }
    )
    JournalGroup.create(
        {
            "name": "OU20 ledger B",
            "excluded_journal_ids": [Command.set((journal_a | journal_c).ids)],
        }
    )
    other_company = env["res.company"].search([("id", "!=", company.id)], limit=1)
    if not other_company:
        # databases without demo data have a single company
        other_company = env["res.company"].create({"name": "OU20 second company"})
    if other_company:
        JournalGroup.create({"name": "OU20 ledger A", "company_id": other_company.id})

    # an archived report with a foldable line and a column
    env["account.report"].create(
        {
            "name": "OU20 archived report",
            "active": False,
            "line_ids": [
                Command.create({"name": "OU20 foldable line", "foldable": True}),
                Command.create({"name": "OU20 plain line", "foldable": False}),
            ],
            "column_ids": [
                Command.create(
                    {"name": "OU20 kept column", "expression_label": "ou20_kept"}
                )
            ],
        }
    )
    # a column of a deleted report (ondelete set null in v19)
    env["account.report.column"].create(
        {"name": "OU20 orphan column", "expression_label": "ou20_orphan"}
    )
    company.quick_edit_mode = "in_invoices"

    # FIFO costing of a company kept only on the company (no ir.default)
    if other_company and "cost_method" in other_company._fields:
        other_company.cost_method = "fifo"
        field = env["ir.model.fields"]._get("product.category", "property_cost_method")
        env.flush_all()
        env.cr.execute(
            "DELETE FROM ir_default WHERE field_id = %s AND company_id = %s",
            (field.id, other_company.id),
        )
        Param.set_param("openupgrade_test_account.fifo_company", str(other_company.id))

    # a company income account kept only on the company (no ir.default)
    if company.income_account_id:
        Param.set_param(
            "openupgrade_test_account.income_account",
            f"{company.id},{company.income_account_id.id}",
        )
        field = env["ir.model.fields"]._get(
            "product.category", "property_account_income_categ_id"
        )
        env.cr.execute(
            "DELETE FROM ir_default WHERE field_id = %s AND company_id = %s",
            (field.id, company.id),
        )

    # an invoice of a company with prices including taxes
    try:
        with env.cr.savepoint():
            tax_included = env["res.company"].create(
                {
                    "name": "OU20 tax included company",
                    "account_price_include": "tax_included",
                }
            )
            env["account.chart.template"].try_loading(
                "generic_coa", tax_included, install_demo=False
            )
            tax_included_invoice = (
                Move.with_company(tax_included)
                .with_context(allowed_company_ids=tax_included.ids)
                .create(
                    {
                        "move_type": "out_invoice",
                        "company_id": tax_included.id,
                        "partner_id": partner.id,
                        "invoice_line_ids": [
                            Command.create(
                                {
                                    "name": "OU20 tax included",
                                    "quantity": 1,
                                    "price_unit": 100.0,
                                    "tax_ids": [Command.clear()],
                                }
                            )
                        ],
                    }
                )
            )
            Param.set_param(
                "openupgrade_test_account.tax_included_invoice",
                str(tax_included_invoice.id),
            )
    except Exception as e:  # noqa: BLE001
        env.invalidate_all()
        _logger.warning("no company with prices including taxes: %s", e)

    # the obsolete LATAM country group of l10n_latam_base
    latam = env.ref("l10n_latam_base.latam", False)
    if latam:
        Param.set_param("openupgrade_test_account.latam_group", str(latam.id))

    # a translated subject of a mail template that v20 changes
    lang = env["res.lang"].search([("code", "!=", "en_US")], limit=1)
    if lang:
        env.ref("account.mail_template_data_payment_receipt").with_context(
            lang=lang.code
        ).subject = "OU20 translated subject"
        Param.set_param("openupgrade_test_account.translated_lang", lang.code)

# account groups (parent accounts in v20)
AccountGroup = env["account.group"]
if not AccountGroup.search([("name", "=like", "OU20 %")]):
    company = env.company
    group_company = env["res.company"].create({"name": "OU20 account group company"})
    Account = env["account.account"]
    Account.create(
        [
            {"code": code, "name": f"OU20 grouped {code}", "account_type": acc_type}
            for code, acc_type in (
                ("OU2101", "asset_current"),
                ("OU2120", "expense"),
                ("OU2150", "asset_current"),
                ("OU21501", "income"),
                ("OU2201", "asset_current"),
            )
        ]
    )
    Account.with_company(group_company).create(
        {
            "code": "OU2160",
            "name": "OU20 grouped OU2160",
            "account_type": "asset_current",
            "company_ids": [Command.set(group_company.ids)],
        }
    )
    groups = AccountGroup.create(
        [
            {
                "name": "OU20 group OU21",
                "code_prefix_start": "OU21",
                "code_prefix_end": "OU21",
                "company_id": company.root_id.id,
            },
            # a range in the group above
            {
                "name": "OU20 group OU211-OU213",
                "code_prefix_start": "OU211",
                "code_prefix_end": "OU213",
                "company_id": company.root_id.id,
            },
            # the prefix is the code of an account
            {
                "name": "OU20 group OU2150",
                "code_prefix_start": "OU2150",
                "code_prefix_end": "OU2150",
                "company_id": company.root_id.id,
            },
            # no account
            {
                "name": "OU20 group OU29",
                "code_prefix_start": "OU29",
                "code_prefix_end": "OU29",
                "company_id": company.root_id.id,
            },
            # the same prefix in another company
            {
                "name": "OU20 group OU21 other company",
                "code_prefix_start": "OU21",
                "code_prefix_end": "OU21",
                "company_id": group_company.id,
            },
        ]
    )
    # an xmlid as the chart templates give
    env["ir.model.data"].create(
        {
            "module": "account",
            "name": "ou20_account_group_OU21",
            "model": "account.group",
            "res_id": groups[0].id,
            "noupdate": True,
        }
    )

# VIES validation on in a company of its own, so that base_vat does not check the
# VAT numbers of the partners other data scripts create online
if not env["res.company"].search([("name", "=", "OU20 VIES company")]):
    vies_company = env["res.company"].create({"name": "OU20 VIES company"})
    env.flush_all()
    if "vat_check_vies" in env["res.company"]._fields:
        env.cr.execute(
            "UPDATE res_company SET vat_check_vies = TRUE WHERE id = %s",
            (vies_company.id,),
        )
env.cr.commit()
# translations of texts that v20 changes, written directly as the language doesn't
# need to be installed
for xml_id in ("account.email_template_mail_gateway_failed",):
    env.cr.execute(
        """
        UPDATE ir_ui_view
        SET arch_db=COALESCE(arch_db, '{}'::jsonb)
            || jsonb_build_object('fr_FR', '<div>OU20 translation</div>')
        WHERE id=%s
        """,
        (env.ref(xml_id).id,),
    )
env.cr.commit()
# columns of v18 that v19 doesn't have, a database upgraded from v18 still has them
env.cr.execute(
    """
    ALTER TABLE account_reconcile_model
    ADD COLUMN IF NOT EXISTS matching_order varchar,
    ADD COLUMN IF NOT EXISTS payment_tolerance_type varchar,
    ADD COLUMN IF NOT EXISTS rule_type varchar
    """
)
reconcile_model = env["account.reconcile.model"].create({"name": "OU20 left over"})
env.flush_all()
env.cr.execute(
    """
    UPDATE account_reconcile_model
    SET matching_order='new_first', payment_tolerance_type='fixed_amount',
        rule_type='invoice_matching'
    WHERE id=%s
    """,
    (reconcile_model.id,),
)
env.cr.commit()
