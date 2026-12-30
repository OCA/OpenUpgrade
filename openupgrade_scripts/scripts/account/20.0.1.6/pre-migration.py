# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from openupgradelib import openupgrade
from psycopg2 import sql

# pylint: disable=odoo-addons-relative-import
from odoo.addons.openupgrade_scripts.latam_identification import (
    move_identification_types,
)

# The inventory valuation closing moved from stock_account to account.
# account loads before stock_account; without these renames account inserts
# a second ir.actions.client with path 'stock-valuation-closing' and violates
# ir_act_client_path_unique, and creates a duplicate closing cron.
_renamed_models = [
    ("stock_account.stock.valuation.report", "account.stock.valuation.report"),
]

_renamed_xmlids = [
    (
        "stock_account.action_report_stock_valuation",
        "account.action_report_stock_valuation",
    ),
    (
        "stock_account.ir_cron_post_stock_valuation",
        "account.ir_cron_post_stock_valuation",
    ),
]

_invoice_types = (
    "out_invoice",
    "out_refund",
    "out_receipt",
    "in_invoice",
    "in_refund",
    "in_receipt",
)


def account_move_line_amount_residual(env):
    """
    v20 computes the residual amounts of every journal item: the balance minus
    its partial reconciliations. v19 did so only for items on reconcilable
    accounts and on cash and credit card accounts; all other items kept 0 and
    reconciled = False, also those with partial reconciliations made while
    their account still allowed reconciliation. Compute these items as v20
    does.
    """
    openupgrade.logged_query(
        env.cr,
        """
        WITH partial AS (
            SELECT parts.line_id,
                SUM(parts.amount) AS amount,
                SUM(parts.amount_currency) AS amount_currency
            FROM (
                SELECT part.debit_move_id AS line_id,
                    -SUM(part.amount) AS amount,
                    -ROUND(SUM(part.debit_amount_currency), cur.decimal_places)
                        AS amount_currency
                FROM account_partial_reconcile part
                JOIN res_currency cur ON cur.id = part.debit_currency_id
                GROUP BY part.debit_move_id, cur.decimal_places
                UNION ALL
                SELECT part.credit_move_id AS line_id,
                    SUM(part.amount) AS amount,
                    ROUND(SUM(part.credit_amount_currency), cur.decimal_places)
                        AS amount_currency
                FROM account_partial_reconcile part
                JOIN res_currency cur ON cur.id = part.credit_currency_id
                GROUP BY part.credit_move_id, cur.decimal_places
            ) parts
            GROUP BY parts.line_id
        ),
        residual AS (
            SELECT aml.id,
                COALESCE(aml.balance, 0) + COALESCE(partial.amount, 0) AS amount,
                COALESCE(aml.amount_currency, 0)
                    + COALESCE(partial.amount_currency, 0) AS amount_currency,
                company_cur.rounding AS company_rounding,
                COALESCE(line_cur.rounding, company_cur.rounding) AS line_rounding
            FROM account_move_line aml
            JOIN account_account acc ON acc.id = aml.account_id
            JOIN res_company rc ON rc.id = aml.company_id
            JOIN res_currency company_cur ON company_cur.id = rc.currency_id
            LEFT JOIN res_currency line_cur ON line_cur.id = aml.currency_id
            LEFT JOIN partial ON partial.line_id = aml.id
            WHERE acc.reconcile IS NOT TRUE
                AND acc.account_type NOT IN ('asset_cash', 'liability_credit_card')
        )
        UPDATE account_move_line aml
        SET amount_residual = r.amount,
            amount_residual_currency = r.amount_currency,
            reconciled = (
                ABS(r.amount) < r.company_rounding / 2
                AND ABS(r.amount_currency) < r.line_rounding / 2
            )
        FROM residual r
        WHERE r.id = aml.id
            AND (
                aml.amount_residual IS DISTINCT FROM r.amount
                OR aml.amount_residual_currency IS DISTINCT FROM r.amount_currency
                OR aml.reconciled IS DISTINCT FROM (
                    ABS(r.amount) < r.company_rounding / 2
                    AND ABS(r.amount_currency) < r.line_rounding / 2
                )
            )
        """,
    )


def account_payment_state(env):
    """
    v19 'in_process' (posted, waiting for the bank) is v20 'paid', and v19
    'paid' (matched with the bank, all invoices paid or validated by hand) is
    v20 'reconciled'. Payments of a cash outstanding account stay 'paid': v20
    does not reconcile them from paid invoices, and its validation refuses
    them. A v19 'in_process' payment whose liquidity lines are fully matched
    becomes 'reconciled', as the v20 compute does. The end-migration
    recomputes the payments without a reconcilable liquidity line. The v19
    value is kept in a legacy column, so a second run gives the same result.
    """
    legacy = openupgrade.get_legacy_name("state")
    if not openupgrade.column_exists(env.cr, "account_payment", legacy):
        openupgrade.copy_columns(env.cr, {"account_payment": [("state", None, None)]})
    openupgrade.logged_query(
        env.cr,
        sql.SQL(
            """
            WITH liquidity AS (
                SELECT p.id, SUM(aml.amount_residual) AS residual
                FROM account_payment p
                JOIN account_move_line aml ON aml.move_id = p.move_id
                LEFT JOIN account_journal aj ON aj.id = p.journal_id
                WHERE p.{legacy} = 'in_process'
                    AND (
                        aml.account_id = p.outstanding_account_id
                        OR aml.account_id = aj.default_account_id
                        OR aml.account_id IN (
                            SELECT pml.payment_account_id
                            FROM account_payment_method_line pml
                            WHERE pml.journal_id = p.journal_id
                        )
                    )
                GROUP BY p.id
            )
            UPDATE account_payment p
            SET state = CASE
                WHEN acc.account_type = 'asset_cash' THEN 'paid'
                WHEN p.{legacy} = 'paid' THEN 'reconciled'
                WHEN ABS(liquidity.residual) < cur.rounding / 2 THEN 'reconciled'
                ELSE 'paid'
            END
            FROM account_payment p2
            LEFT JOIN account_account acc ON acc.id = p2.outstanding_account_id
            LEFT JOIN liquidity ON liquidity.id = p2.id
            LEFT JOIN res_company rc ON rc.id = p2.company_id
            LEFT JOIN res_currency cur ON cur.id = rc.currency_id
            WHERE p2.id = p.id AND p.{legacy} IN ('in_process', 'paid')
            """
        ).format(legacy=sql.Identifier(legacy)),
    )


def account_payment_commercial_partner_id(env):
    """Pre-fill the new stored field instead of an ORM compute per payment."""
    openupgrade.add_columns(
        env,
        [
            (
                "account.payment",
                "commercial_partner_id",
                "many2one",
                None,
                "account_payment",
            )
        ],
    )
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE account_payment p
        SET commercial_partner_id = rp.commercial_partner_id
        FROM res_partner rp
        WHERE rp.id = p.partner_id AND p.commercial_partner_id IS NULL
        """,
    )


def account_move_review_state(env):
    """
    checked (v19) becomes review_state. A checked posted entry is 'reviewed',
    an unchecked posted entry is 'todo' (the v19 'To Review' list, NULL
    included as in v19), draft and cancelled entries are 'no_review'. The
    column is filled here, so Odoo does not first set 'no_review' everywhere.
    """
    if not openupgrade.column_exists(env.cr, "account_move", "checked"):
        return
    openupgrade.add_columns(
        env, [("account.move", "review_state", "selection", None, "account_move")]
    )
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE account_move
        SET review_state = CASE
            WHEN state != 'posted' THEN 'no_review'
            WHEN checked THEN 'reviewed'
            ELSE 'todo'
        END
        WHERE review_state IS NULL
        """,
    )


def account_move_document_tax_mode(env):
    """
    New required field on invoices, computed from the company setting. Fill it
    in SQL instead of an ORM compute over all entries.
    """
    openupgrade.add_columns(
        env,
        [("account.move", "document_tax_mode", "selection", None, "account_move")],
    )
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE account_move am
        SET document_tax_mode = COALESCE(rc.account_price_include, 'tax_excluded')
        FROM res_company rc
        WHERE rc.id = am.company_id
            AND am.move_type IN %s
            AND am.document_tax_mode IS NULL
        """,
        (_invoice_types,),
    )


def account_report_column_without_report(env):
    """
    report_id is required in v20 (ondelete cascade). v19 emptied it when the
    report was deleted (ondelete set null); such columns belong to no report.
    """
    openupgrade.logged_query(
        env.cr, "DELETE FROM account_report_column WHERE report_id IS NULL"
    )


def account_move_line_deductible_percentage(env):
    """
    deductible_amount was a percentage (100 = fully deductible),
    deductible_percentage is a share (1.0). Lines without a value get the
    default 1.0, as the column default does for new lines.
    """
    if not openupgrade.column_exists(env.cr, "account_move_line", "deductible_amount"):
        return
    openupgrade.add_columns(
        env,
        [
            (
                "account.move.line",
                "deductible_percentage",
                "float",
                1.0,
                "account_move_line",
                "double precision",
            )
        ],
    )
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE account_move_line
        SET deductible_percentage = deductible_amount / 100.0
        WHERE deductible_amount IS NOT NULL
            AND deductible_amount != 100
            AND deductible_percentage IS DISTINCT FROM deductible_amount / 100.0
        """,
    )


def account_reconcile_model_leftover_columns(env):
    """
    v18 had these fields, v19 did not and v20 has them again. The columns of a
    database upgraded from v18 still hold the v18 values: rule_type
    'invoice_matching' and 'writeoff_suggestion' are not valid in v20. Move
    them out of the way, so that the models get the v20 defaults.
    """
    for column in ("matching_order", "payment_tolerance_type", "rule_type"):
        if openupgrade.column_exists(env.cr, "account_reconcile_model", column):
            openupgrade.rename_columns(
                env.cr, {"account_reconcile_model": [(column, None)]}
            )


@openupgrade.migrate()
def migrate(env, version):
    account_reconcile_model_leftover_columns(env)
    openupgrade.rename_models(env.cr, _renamed_models)
    openupgrade.rename_xmlids(env.cr, _renamed_xmlids)
    # noupdate switched: the cron is a regular data record in account
    openupgrade.set_xml_ids_noupdate_value(
        env, "account", ["ir_cron_post_stock_valuation"], False
    )
    account_move_line_amount_residual(env)
    account_payment_state(env)
    account_payment_commercial_partner_id(env)
    account_move_review_state(env)
    account_move_document_tax_mode(env)
    account_move_line_deductible_percentage(env)
    # l10n_latam_base is merged into account: move the numbers of its
    # generic types (passport, foreign id) out of vat, also when no
    # Latin American localization is installed
    move_identification_types(env, "account", {}, generic=True)
    account_report_column_without_report(env)
    # new boolean with default on a large table: a column default is quicker
    # than the update of every row by the ORM
    openupgrade.add_columns(
        env,
        [("account.move", "inventory_closing", "boolean", False, "account_move")],
    )
