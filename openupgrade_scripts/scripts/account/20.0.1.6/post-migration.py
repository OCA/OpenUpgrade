# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from openupgradelib import openupgrade
from psycopg2 import sql

# v19 company fields that v20 reads from the ir.default of the product
# category field (company_default_for)
_company_category_defaults = [
    ("income_account_id", "property_account_income_categ_id"),
    ("expense_account_id", "property_account_expense_categ_id"),
    ("account_stock_journal_id", "property_stock_journal"),
    ("account_stock_valuation_id", "property_stock_valuation_account_id"),
    ("inventory_valuation", "property_valuation"),
    ("cost_method", "property_cost_method"),
]


def res_company_category_defaults(env):
    """
    v20 reads these company fields from the ir.default of the product category
    field. v19 kept both in sync on every company write; add the default where
    a company has a value but no company default, so no setting gets lost.
    Written in SQL: the ORM would check selection values against the account
    field, which lacks 'fifo' until stock_account is loaded.
    """
    for column, category_field in _company_category_defaults:
        if not openupgrade.column_exists(env.cr, "res_company", column):
            continue
        env.cr.execute(
            """
            SELECT imf.id FROM ir_model_fields imf
            WHERE imf.model = 'product.category' AND imf.name = %s
            """,
            (category_field,),
        )
        row = env.cr.fetchone()
        if not row:
            continue
        openupgrade.logged_query(
            env.cr,
            sql.SQL(
                """
                INSERT INTO ir_default (field_id, company_id, json_value,
                    create_uid, create_date, write_uid, write_date)
                SELECT %(field)s, rc.id, to_jsonb(rc.{column})::text,
                    %(uid)s, now() AT TIME ZONE 'UTC', %(uid)s, now() AT TIME ZONE 'UTC'
                FROM res_company rc
                WHERE rc.{column} IS NOT NULL
                    AND NOT EXISTS (
                        SELECT 1 FROM ir_default d
                        WHERE d.field_id = %(field)s
                            AND d.company_id = rc.id
                            AND d.user_id IS NULL
                            AND d.condition IS NULL
                    )
                """
            ).format(column=sql.Identifier(column)),
            {"field": row[0], "uid": env.uid},
        )
    # the defaults are cached (ir.default: 'default')
    env.transaction.invalidate_ormcache("default")
    env.invalidate_all()


def res_partner_global_location_number(env):
    """
    The GLN of account_add_gln is no longer stored; v20 reads it from the
    partner's additional identifiers (key EAN_GLN).
    """
    if not openupgrade.column_exists(
        env.cr, "res_partner", "global_location_number"
    ) or not openupgrade.column_exists(env.cr, "res_partner", "additional_identifiers"):
        return
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE res_partner
        SET additional_identifiers = COALESCE(additional_identifiers, '{}'::jsonb)
            || jsonb_build_object('EAN_GLN', TRIM(global_location_number))
        WHERE TRIM(COALESCE(global_location_number, '')) != ''
            AND NOT COALESCE(additional_identifiers, '{}'::jsonb) ? 'EAN_GLN'
        """,
    )


def account_journal_group(env):
    """
    v19 ledger groups listed the journals they exclude, v20 ledgers list the
    journals they include (one ledger per journal, none = local GAAP), and the
    ledger filters add up. Per journal, by the ledgers of its company:
    - no ledger excludes it: local GAAP;
    - only one ledger includes it: that ledger;
    - every ledger excludes it: a new ledger 'Excluded from v19 ledgers', so
      local GAAP shows what each v19 ledger showed;
    - several but not all ledgers include it: v20 cannot express this; the
      journal stays in local GAAP and is logged.
    The ledger name is unique across companies in v20: ledgers with the same
    name are merged into the oldest one.
    """
    cr = env.cr
    if not openupgrade.table_exists(cr, "account_journal_account_journal_group_rel"):
        return
    openupgrade.logged_query(
        cr,
        """
        CREATE TEMP TABLE ou_journal_ledger ON COMMIT DROP AS
        WITH applicable AS (
            SELECT aj.id AS journal_id, ajg.id AS group_id,
                EXISTS (
                    SELECT 1 FROM account_journal_account_journal_group_rel rel
                    WHERE rel.account_journal_id = aj.id
                        AND rel.account_journal_group_id = ajg.id
                ) AS excluded
            FROM account_journal aj
            JOIN res_company jc ON jc.id = aj.company_id
            CROSS JOIN account_journal_group ajg
            LEFT JOIN res_company gc ON gc.id = ajg.company_id
            WHERE ajg.company_id IS NULL
                OR jc.parent_path LIKE gc.parent_path || '%%'
        )
        SELECT journal_id,
            COUNT(*) AS n_groups,
            COUNT(*) FILTER (WHERE NOT excluded) AS n_included,
            MIN(group_id) FILTER (WHERE NOT excluded) AS group_id
        FROM applicable
        GROUP BY journal_id
        """,
    )
    openupgrade.logged_query(
        cr,
        """
        UPDATE account_journal aj
        SET journal_group_id = jl.group_id
        FROM ou_journal_ledger jl
        WHERE jl.journal_id = aj.id
            AND jl.n_groups > 1
            AND jl.n_included = 1
            AND aj.journal_group_id IS NULL
        """,
    )
    cr.execute(
        """
        SELECT jl.journal_id FROM ou_journal_ledger jl
        JOIN account_journal aj ON aj.id = jl.journal_id
        WHERE jl.n_included = 0 AND aj.journal_group_id IS NULL
        """
    )
    excluded_ids = [row[0] for row in cr.fetchall()]
    if excluded_ids:
        name = "Excluded from v19 ledgers"
        ledger = env["account.journal.group"].search([("name", "=", name)], limit=1)
        if not ledger:
            ledger = env["account.journal.group"].create(
                {"name": name, "sequence": 100}
            )
        openupgrade.logger.warning(
            "Journals %s are excluded from every v19 ledger of their company; "
            "they are put in the new ledger %r, so local GAAP shows what each "
            "v19 ledger showed. Rename or rearrange it as needed.",
            excluded_ids,
            name,
        )
        openupgrade.logged_query(
            cr,
            "UPDATE account_journal SET journal_group_id = %s WHERE id IN %s",
            (ledger.id, tuple(excluded_ids)),
        )
    cr.execute(
        """
        SELECT jl.journal_id FROM ou_journal_ledger jl
        WHERE jl.n_included > 1 AND jl.n_included < jl.n_groups
        """
    )
    partial_ids = [row[0] for row in cr.fetchall()]
    if partial_ids:
        openupgrade.logger.warning(
            "Journals %s are excluded from some ledgers but included in several "
            "others; v20 allows one ledger per journal, they stay in local GAAP",
            partial_ids,
        )
    cr.execute("DROP TABLE ou_journal_ledger")
    openupgrade.logged_query(
        cr,
        """
        CREATE TEMP TABLE ou_journal_group_merge ON COMMIT DROP AS
        SELECT ajg.id AS old_id, keep.id AS new_id
        FROM account_journal_group ajg
        JOIN LATERAL (
            SELECT MIN(g2.id) AS id FROM account_journal_group g2
            WHERE g2.name->>'en_US' = ajg.name->>'en_US'
        ) keep ON keep.id != ajg.id
        """,
    )
    openupgrade.logged_query(
        cr,
        """
        UPDATE account_journal aj
        SET journal_group_id = m.new_id
        FROM ou_journal_group_merge m
        WHERE aj.journal_group_id = m.old_id
        """,
    )
    openupgrade.logged_query(
        cr,
        """
        DELETE FROM ir_model_data
        WHERE model = 'account.journal.group'
            AND res_id IN (SELECT old_id FROM ou_journal_group_merge)
        """,
    )
    openupgrade.logged_query(
        cr,
        """
        DELETE FROM account_journal_group
        WHERE id IN (SELECT old_id FROM ou_journal_group_merge)
        """,
    )
    cr.execute("DROP TABLE ou_journal_group_merge")
    env.invalidate_all()


def account_report_active(env):
    """
    active is computed from a company dependent value with active_fallback
    (default True) as fallback. Keep the reports archived in v19 archived.
    """
    if not openupgrade.column_exists(env.cr, "account_report", "active"):
        return
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE account_report
        SET active_fallback = FALSE
        WHERE active IS FALSE AND active_fallback IS DISTINCT FROM FALSE
        """,
    )


def account_report_line_foldability(env):
    """
    foldable becomes foldability. As the upgrade_code script 19.3 of Odoo does
    for the report data: a foldable line stays 'foldable', the others keep the
    value computed by v20.
    """
    if not openupgrade.column_exists(env.cr, "account_report_line", "foldable"):
        return
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE account_report_line
        SET foldability = 'foldable'
        WHERE foldable AND foldability IS DISTINCT FROM 'foldable'
        """,
    )


def res_company_quick_edit_mode(env):
    """
    v19 enabled quick encoding by setting a mode, and the mode also let users
    edit the sequence of the documents. v20 has a switch for each
    (quick_edit_mode_enabled, document_sequence_editable): enable both where
    v19 had a mode.
    """
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE res_company
        SET quick_edit_mode_enabled = TRUE,
            document_sequence_editable = TRUE
        WHERE quick_edit_mode IS NOT NULL
            AND (
                quick_edit_mode_enabled IS NOT TRUE
                OR document_sequence_editable IS NOT TRUE
            )
        """,
    )


def account_group_parent_accounts(env):
    """
    v20 replaces account groups (ranges of code prefixes) by a hierarchy of
    accounts (parent_id). As Odoo's upgrade_code 19.3 does for the groups of its
    chart templates, each group becomes an archived account of its company with
    the name of the group, the code 'start' or 'start-end' (none if an account of
    the company has it already, or if v20 doesn't accept it as a code), and the
    type of the last account (by code) of the group; groups without accounts are
    left out. The parent group becomes the parent account, and each account gets
    the most specific group of its code as parent, as v19 computed it (in the
    root company of the group; an account of several root companies with
    different groups gets none). The xmlids of the groups (chart templates) move
    to their accounts. The table account_group stays, its column account_id
    holds the new account.
    """
    cr = env.cr
    if not openupgrade.table_exists(cr, "account_group"):
        return
    if not openupgrade.column_exists(cr, "account_group", "account_id"):
        openupgrade.logged_query(
            cr, "ALTER TABLE account_group ADD COLUMN account_id INTEGER"
        )
    # the accounts of each group (v19 compute of account.account#group_id),
    # without the accounts made from groups
    openupgrade.logged_query(
        cr,
        """
        CREATE TEMP TABLE ou_account_group_match ON COMMIT DROP AS
        SELECT ag.id AS group_id, ag.company_id, aa.id AS account_id,
            aa.account_type, aa.code_store->>(ag.company_id::text) AS code,
            char_length(ag.code_prefix_start) AS prefix_length
        FROM account_group ag
        JOIN res_company gc ON gc.id = ag.company_id
        JOIN account_account aa
            ON ag.code_prefix_start <= LEFT(
                aa.code_store->>(ag.company_id::text),
                char_length(ag.code_prefix_start)
            )
            AND ag.code_prefix_end >= LEFT(
                aa.code_store->>(ag.company_id::text),
                char_length(ag.code_prefix_end)
            )
        WHERE EXISTS (
                SELECT 1 FROM account_account_res_company_rel rel
                JOIN res_company rc ON rc.id = rel.res_company_id
                WHERE rel.account_account_id = aa.id
                    AND rc.parent_path LIKE gc.parent_path || '%%'
            )
            AND NOT EXISTS (
                SELECT 1 FROM account_group made WHERE made.account_id = aa.id
            )
        """,
    )
    openupgrade.logged_query(
        cr,
        """
        CREATE TEMP TABLE ou_account_group_new ON COMMIT DROP AS
        SELECT DISTINCT ON (m.group_id) m.group_id, m.company_id, m.account_type,
            CASE
                WHEN ag.code_prefix_start = ag.code_prefix_end
                THEN ag.code_prefix_start
                ELSE ag.code_prefix_start || '-' || ag.code_prefix_end
            END AS code
        FROM ou_account_group_match m
        JOIN account_group ag ON ag.id = m.group_id
        WHERE ag.account_id IS NULL
        ORDER BY m.group_id, m.code COLLATE "C" DESC, m.account_id DESC
        """,
    )
    # account codes are unique per company (archived accounts included)
    openupgrade.logged_query(
        cr,
        """
        UPDATE ou_account_group_new n
        SET code = NULL
        WHERE n.code !~ '^[A-Za-z0-9.-]+$'
            OR char_length(n.code) > 64
            OR EXISTS (
                SELECT 1 FROM account_account aa
                WHERE aa.code_store->>(n.company_id::text) = n.code
            )
        """,
    )
    cr.execute(
        "SELECT ARRAY_AGG(group_id ORDER BY group_id) FROM ou_account_group_new "
        "WHERE code IS NULL"
    )
    without_code = cr.fetchone()[0]
    if without_code:
        openupgrade.logger.warning(
            "The accounts made from the account groups %s get no code: the code "
            "of the group is used by an account or not a valid account code",
            without_code,
        )
    openupgrade.logged_query(
        cr,
        """
        UPDATE account_group ag
        SET account_id = nextval(pg_get_serial_sequence('account_account', 'id'))
        FROM ou_account_group_new n
        WHERE n.group_id = ag.id
        """,
    )
    openupgrade.logged_query(
        cr,
        """
        INSERT INTO account_account (
            id, name, code_store, account_type, active, reconcile, non_trade,
            create_uid, create_date, write_uid, write_date
        )
        SELECT ag.account_id, ag.name,
            CASE WHEN n.code IS NOT NULL
                THEN jsonb_build_object(n.company_id::text, n.code)
            END,
            n.account_type, FALSE,
            n.account_type IN ('asset_receivable', 'liability_payable'), FALSE,
            ag.create_uid, COALESCE(ag.create_date, NOW() AT TIME ZONE 'UTC'),
            ag.write_uid, COALESCE(ag.write_date, NOW() AT TIME ZONE 'UTC')
        FROM ou_account_group_new n
        JOIN account_group ag ON ag.id = n.group_id
        """,
    )
    openupgrade.logged_query(
        cr,
        """
        INSERT INTO account_account_res_company_rel
            (account_account_id, res_company_id)
        SELECT ag.account_id, n.company_id
        FROM ou_account_group_new n
        JOIN account_group ag ON ag.id = n.group_id
        ON CONFLICT DO NOTHING
        """,
    )
    # the hierarchy of the groups
    openupgrade.logged_query(
        cr,
        """
        UPDATE account_account aa
        SET parent_id = parent.account_id
        FROM account_group ag
        JOIN account_group parent ON parent.id = ag.parent_id
        WHERE aa.id = ag.account_id
            AND parent.account_id IS NOT NULL
            AND aa.parent_id IS NULL
        """,
    )
    # an account goes under its most specific group, per root company
    openupgrade.logged_query(
        cr,
        """
        CREATE TEMP TABLE ou_account_group_parent ON COMMIT DROP AS
        SELECT DISTINCT ON (m.account_id, m.company_id)
            m.account_id, ag.account_id AS parent_id
        FROM ou_account_group_match m
        JOIN account_group ag ON ag.id = m.group_id
        WHERE ag.account_id IS NOT NULL
        ORDER BY m.account_id, m.company_id, m.prefix_length DESC, m.group_id
        """,
    )
    openupgrade.logged_query(
        cr,
        """
        UPDATE account_account aa
        SET parent_id = p.parent_id
        FROM (
            SELECT account_id, MIN(parent_id) AS parent_id
            FROM ou_account_group_parent
            GROUP BY account_id
            HAVING COUNT(DISTINCT parent_id) = 1
        ) p
        WHERE aa.id = p.account_id AND aa.parent_id IS NULL
        """,
    )
    cr.execute(
        """
        SELECT ARRAY_AGG(account_id ORDER BY account_id) FROM (
            SELECT account_id FROM ou_account_group_parent
            GROUP BY account_id
            HAVING COUNT(DISTINCT parent_id) > 1
        ) shared
        """
    )
    shared = cr.fetchone()[0]
    if shared:
        openupgrade.logger.warning(
            "The accounts %s belong to account groups of several root "
            "companies; v20 has one parent account per account, they get none",
            shared,
        )
    cr.execute(
        "SELECT ARRAY_AGG(id ORDER BY id) FROM account_group WHERE account_id IS NULL"
    )
    empty = cr.fetchone()[0]
    if empty:
        openupgrade.logger.warning(
            "The account groups %s have no account; as in Odoo's chart templates, "
            "they are not converted to parent accounts (they stay in the table "
            "account_group)",
            empty,
        )
    # the xmlids of the chart templates (noupdate) go to the new accounts
    openupgrade.logged_query(
        cr,
        """
        UPDATE ir_model_data imd
        SET model = 'account.account', res_id = ag.account_id
        FROM account_group ag
        WHERE imd.model = 'account.group'
            AND imd.res_id = ag.id
            AND ag.account_id IS NOT NULL
            AND imd.noupdate
        """,
    )
    cr.execute(
        "DROP TABLE ou_account_group_match, ou_account_group_new, "
        "ou_account_group_parent"
    )
    env.invalidate_all()
    env["account.account"]._parent_store_compute()
    env.invalidate_all()


def install_l10n_eu_account_vies(env):
    """
    The VIES validation of VAT numbers (base_vat in v19, merged into base, the
    setting vat_check_vies is in account now) is the module l10n_eu_account_vies
    in v20, which is not installed automatically: the account settings install
    it when saved with the setting on. Install it where a company has the
    setting on, so that VAT numbers are checked as in v19 (with its cron, which
    base_vat had as well). The column vies_valid of the partners stays.
    """
    cr = env.cr
    if not openupgrade.column_exists(cr, "res_company", "vat_check_vies"):
        return
    cr.execute("SELECT 1 FROM res_company WHERE vat_check_vies LIMIT 1")
    if not cr.fetchone():
        return
    module = env["ir.module.module"].search(
        [("name", "=", "l10n_eu_account_vies"), ("state", "=", "uninstalled")]
    )
    if module:
        module.button_install()


@openupgrade.migrate()
def migrate(env, version):
    openupgrade.load_data(env, "account", "20.0.1.6/noupdate_changes.xml")
    openupgrade.delete_record_translations(
        env.cr, "account", ["email_template_mail_gateway_failed"], ["arch_db"]
    )
    openupgrade.delete_record_translations(
        env.cr,
        "account",
        [
            "email_template_edi_invoice",
            "email_template_edi_self_billing_invoice",
            "mail_template_data_payment_receipt",
        ],
        ["body_html"],
    )
    openupgrade.delete_record_translations(
        env.cr, "account", ["mail_template_data_payment_receipt"], ["subject"]
    )
    res_company_category_defaults(env)
    res_company_quick_edit_mode(env)
    res_partner_global_location_number(env)
    account_journal_group(env)
    account_report_active(env)
    account_report_line_foldability(env)
    account_group_parent_accounts(env)
    install_l10n_eu_account_vies(env)
