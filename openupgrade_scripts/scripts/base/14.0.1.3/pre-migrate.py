# Copyright 2020 Odoo Community Association (OCA)
# Copyright 2020 Opener B.V. <stefan@opener.am>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
import logging

from openupgradelib import openupgrade
from psycopg2 import sql

from odoo import tools

_logger = logging.getLogger(__name__)

try:
    # pylint: disable=odoo-addons-relative-import
    from odoo.addons.openupgrade_scripts.apriori import merged_modules, renamed_modules
except ImportError:
    renamed_modules = {}
    merged_modules = {}
    _logger.warning(
        "You are using openupgrade_framework without having"
        " openupgrade_scripts module available."
        " The upgrade process will not work properly."
    )

module_category_xmlid_renames = [
    # Module category renames were not detected by the analyze. These records
    # are created on the fly when initializing a new database in
    # odoo/modules/db.py
    (
        "base.module_category_accounting_expenses",
        "base.module_category_human_resources_expenses",
    ),
    ("base.module_category_discuss", "base.module_category_productivity_discuss"),
    (
        "base.module_category_localization",
        "base.module_category_accounting_localizations",
    ),
    (
        "base.module_category_localization_account_charts",
        "base.module_category_accounting_localizations_account_charts",
    ),
    ("base.module_category_marketing_survey", "base.module_category_marketing_surveys"),
    (
        "base.module_category_operations_helpdesk",
        "base.module_category_services_helpdesk",
    ),
    (
        "base.module_category_operations_inventory",
        "base.module_category_inventory_inventory",
    ),
    (
        "base.module_category_operations_inventory_delivery",
        "base.module_category_inventory_delivery",
    ),
    (
        "base.module_category_operations_maintenance",
        "base.module_category_manufacturing_maintenance",
    ),
    (
        "base.module_category_operations_project",
        "base.module_category_services_project",
    ),
    (
        "base.module_category_operations_purchase",
        "base.module_category_inventory_purchase",
    ),
    (
        "base.module_category_operations_timesheets",
        "base.module_category_services_timesheets",
    ),
]


def deduplicate_ir_properties(cr):
    # delete duplicates in ir_property due to new constrain
    # see https://github.com/odoo/odoo/commit/e85faf398659a5beb0b1570a06af64dcf78dc1c8
    openupgrade.logged_query(
        cr,
        """
        DELETE FROM ir_property
        WHERE id IN (
            SELECT id
            FROM (
                SELECT id, row_number() over (
                    partition BY fields_id, company_id, res_id ORDER BY id DESC) AS rnum
                FROM ir_property
            ) t
            WHERE t.rnum > 1)""",
    )


def merge_filipino_into_tagalog(cr):
    """Merge the fil_PH language into tl_PH, which 14.0 keeps as Filipino.

    fil_PH is no longer in res.lang.csv: the end of the update deletes its
    record, and res.lang refuses to delete an active language. Its code is
    moved to tl_PH in every character column named lang, *_lang or
    *_lang_code and in ir_default, the references to its id are moved to
    tl_PH, and fil_PH is deactivated so that its deletion goes through.
    """
    cr.execute("SELECT id, active FROM res_lang WHERE code = 'fil_PH'")
    old = cr.fetchone()
    if not old:
        return
    old_id, old_active = old
    cr.execute("SELECT id FROM res_lang WHERE code = 'tl_PH'")
    new = cr.fetchone()
    if new:
        new_id = new[0]
    else:
        # Copy fil_PH under the code and XML-ID 14.0 loads for tl_PH
        cr.execute(
            """SELECT column_name FROM information_schema.columns
            WHERE table_schema = current_schema() AND table_name = 'res_lang'
                AND column_name NOT IN ('id', 'code', 'iso_code', 'url_code', 'name')
            ORDER BY ordinal_position"""
        )
        columns = sql.SQL(", ").join(
            sql.Identifier(column) for column, in cr.fetchall()
        )
        openupgrade.logged_query(
            cr,
            sql.SQL(
                """INSERT INTO res_lang (code, iso_code, url_code, name, {columns})
                SELECT 'tl_PH', 'tl', 'tl', 'Tagalog / Filipino', {columns}
                FROM res_lang WHERE id = %s RETURNING id"""
            ).format(columns=columns),
            (old_id,),
        )
        new_id = cr.fetchone()[0]
        openupgrade.logged_query(
            cr,
            """INSERT INTO ir_model_data (module, name, model, res_id, noupdate)
            VALUES ('base', 'lang_tl', 'res.lang', %s, FALSE)""",
            (new_id,),
        )
    if old_active:
        openupgrade.logged_query(
            cr, "UPDATE res_lang SET active = TRUE WHERE id = %s", (new_id,)
        )
    # Drop the translations tl_PH already has, as the unique indexes of
    # ir_translation would reject them
    openupgrade.logged_query(
        cr,
        """
        DELETE FROM ir_translation o
        USING ir_translation n
        WHERE o.lang = 'fil_PH' AND n.lang = 'tl_PH' AND n.type = o.type AND (
            (o.type = 'code' AND md5(n.src) = md5(o.src))
            OR (o.type = 'model' AND n.name = o.name AND n.res_id = o.res_id)
            OR (o.type = 'model_terms' AND n.name = o.name
                AND n.res_id = o.res_id AND md5(n.src) = md5(o.src))
            OR (o.type NOT IN ('code', 'model', 'model_terms')
                AND n.name = o.name AND md5(n.src) = md5(o.src)
                AND n.res_id IS NOT DISTINCT FROM o.res_id))
        """,
    )
    cr.execute(
        """SELECT c.table_name, c.column_name
        FROM information_schema.columns c
        JOIN information_schema.tables t
            ON t.table_schema = c.table_schema AND t.table_name = c.table_name
        WHERE c.table_schema = current_schema() AND t.table_type = 'BASE TABLE'
            AND c.data_type IN ('character varying', 'text')
            AND c.column_name ~ '(^|_)lang(_code)?$'
        ORDER BY 1, 2"""
    )
    for table, column in cr.fetchall():
        openupgrade.logged_query(
            cr,
            sql.SQL("UPDATE {t} SET {c} = 'tl_PH' WHERE {c} = 'fil_PH'").format(
                t=sql.Identifier(table), c=sql.Identifier(column)
            ),
            skip_no_result=True,
        )
    openupgrade.logged_query(
        cr,
        """
        UPDATE ir_default SET json_value = '"tl_PH"'
        WHERE json_value = '"fil_PH"' AND field_id IN (
            SELECT id FROM ir_model_fields WHERE name = 'lang')
        """,
        skip_no_result=True,
    )
    # Move the references to the id of fil_PH; a relation table keeps one
    # row per pair, so the rows already pointing to tl_PH win
    cr.execute(
        """SELECT con.conrelid::regclass::text, att.attname,
            NOT EXISTS (
                SELECT 1 FROM pg_attribute
                WHERE attrelid = con.conrelid AND attname = 'id'
                    AND NOT attisdropped)
        FROM pg_constraint con
        JOIN pg_attribute att
            ON att.attrelid = con.conrelid AND att.attnum = con.conkey[1]
        WHERE con.contype = 'f' AND con.confrelid = 'res_lang'::regclass
            AND array_length(con.conkey, 1) = 1
            AND con.confkey = ARRAY[(
                SELECT attnum FROM pg_attribute
                WHERE attrelid = 'res_lang'::regclass AND attname = 'id')]
        ORDER BY 1, 2"""
    )
    for table, column, relation in cr.fetchall():
        args = {"old": old_id, "new": new_id}
        if relation:
            openupgrade.logged_query(
                cr,
                sql.SQL(
                    """DELETE FROM {t} o WHERE {c} = %(old)s AND EXISTS (
                    SELECT 1 FROM {t} n WHERE n.{c} = %(new)s
                        AND (row_to_json(n)::jsonb - {k})
                            = (row_to_json(o)::jsonb - {k}))"""
                ).format(
                    t=sql.Identifier(table),
                    c=sql.Identifier(column),
                    k=sql.Literal(column),
                ),
                args,
                skip_no_result=True,
            )
        openupgrade.logged_query(
            cr,
            sql.SQL("UPDATE {t} SET {c} = %(new)s WHERE {c} = %(old)s").format(
                t=sql.Identifier(table), c=sql.Identifier(column)
            ),
            args,
            skip_no_result=True,
        )
    openupgrade.logged_query(
        cr, "UPDATE res_lang SET active = FALSE WHERE id = %s", (old_id,)
    )


def uninstall_conflicting_it_edi(cr):
    it_edi_conflicting_modules = ("l10n_it_edi", "l10n_it_fatturapa")
    if all(openupgrade.is_module_installed(cr, m) for m in it_edi_conflicting_modules):
        # Mark as 'to_remove' to avoid raising a conflict; it will be installed anyway,
        # but we will uninstall it for good in end-migration.
        openupgrade.logged_query(
            cr,
            """
            UPDATE ir_module_module
            SET state='to remove'
            WHERE name = 'l10n_it_edi'""",
        )


@openupgrade.migrate(use_env=False)
def migrate(cr, version):
    """
    Don't request an env for the base pre migration as flushing the env in
    odoo/modules/registry.py will break on the 'base' module not yet having
    been instantiated.
    """
    if "openupgrade_framework" not in tools.config["server_wide_modules"]:
        logging.error(
            "openupgrade_framework is not preloaded. You are highly "
            "recommended to run the Odoo with --load=openupgrade_framework "
            "when migrating your database."
        )
    # Rename xmlids of module categories with allow_merge
    openupgrade.rename_xmlids(cr, module_category_xmlid_renames, allow_merge=True)
    # Update ir_model_data timestamps from obsolete columns
    openupgrade.logged_query(
        cr,
        """
        UPDATE ir_model_data
        SET create_date = COALESCE(date_init, create_date),
            write_date = COALESCE(date_update, write_date)
        WHERE (create_date IS NULL OR write_date IS NULL) AND
            (date_init IS NOT NULL OR date_update IS NOT NULL)
        """,
    )
    # Set default values from odoo/addons/base/data/base_data.sql
    cr.execute(
        """ ALTER TABLE ir_model_data
        ALTER COLUMN create_date
        SET DEFAULT NOW() AT TIME ZONE 'UTC',
        ALTER COLUMN write_date
        SET DEFAULT NOW() AT TIME ZONE 'UTC'
    """
    )
    # Perform module renames and merges

    # edi_oca has been merged into oca/edi 12.0, so move the rename of edi
    # to merged in case it already exists at this point (we still need the
    # rename when migrating just a v13 db
    cr.execute("SELECT 1 FROM ir_module_module WHERE name='edi_oca'")
    if cr.fetchall():
        merged_modules["edi"] = renamed_modules.pop("edi")

    openupgrade.update_module_names(
        cr, renamed_modules.items(), environment_namespec=True
    )
    openupgrade.update_module_names(
        cr, merged_modules.items(), merge_modules=True, environment_namespec=True
    )
    openupgrade.clean_transient_models(cr)
    uninstall_conflicting_it_edi(cr)
    # Migrate partners from Fil to Tagalog
    # See https://github.com/odoo/odoo/commit/194ed76c5cc9
    merge_filipino_into_tagalog(cr)
    openupgrade.logged_query(
        cr, "UPDATE res_partner SET lang = 'tl_PH' WHERE lang = 'fil_PH'"
    )
    deduplicate_ir_properties(cr)
    # Now Odoo supports disabling data exports, which is the main feature that
    # the module web_disable_export_group provided. Although the module isn't completly
    # merged into core as it allows to differentiate which type of export users can use.
    # This might be unnecessary for some module users that would drop the module while
    # others might want to keep it. To make the transition transparent for both cases,
    # we put this migration script here.
    cr.execute(
        """
            SELECT id FROM ir_model_data
            WHERE module='web_disable_export_group' AND name='group_export_data'
        """
    )
    if cr.fetchone():
        openupgrade.rename_xmlids(
            cr,
            [
                (
                    "web_disable_export_group.group_export_data",
                    "base.group_allow_export",
                )
            ],
        )
