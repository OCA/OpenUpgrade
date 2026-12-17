# Copyright 2025 Hunki Enterprises BV
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import re

from openupgradelib import openupgrade
from psycopg2 import sql

from odoo.addons.openupgrade_scripts.apriori import merged_modules, renamed_modules

_renamed_xmlids = [
    (
        "base.lang_sr_RS",
        "base.lang_sr@Cyrl",
    ),
    (
        "spreadsheet_dashboard.dashboard_management",
        "base.module_category_productivity_dashboard",
    ),
]


def _fix_list_view_type(cr):
    """
    Former tree views have view type list now.

    It's not strictly necessary to change this, but squelches a lot of warnings
    in the log
    """
    openupgrade.logged_query(cr, "UPDATE ir_ui_view SET type='list' WHERE type='tree'")


def _fix_list_view_mode(cr):
    """
    Previous actions had a default value of tree,form, but now the default is list,form.
    If any records do not define this field explicitly,
    the default value from the previous version is kept, which causes an error.
    """
    openupgrade.logged_query(
        cr,
        r"""UPDATE ir_act_window
            SET view_mode = REGEXP_REPLACE(view_mode, '(^|,)tree(,|$)', '\1list\2', 'g')
        WHERE view_mode ~ '(^|,)tree(,|$)'
        """,
    )


def _fix_serbian_res_lang_record(cr):
    """
    ISO code of Serbian (Cyrillic) has been changed. The code is also stored in
    the columns holding a language (res_partner.lang, mail_template.lang...) and
    as key of the translated jsonb values: move them too, otherwise they point
    to a language that no longer exists and the translations are lost.
    """
    old_code, new_code = "sr_RS", "sr@Cyrl"
    cr.execute("SELECT 1 FROM res_lang WHERE code = %s", (old_code,))
    if not cr.fetchone():
        return
    openupgrade.logged_query(
        cr, "UPDATE res_lang SET code='sr@Cyrl', iso_code='sr@Cyrl' WHERE code='sr_RS'"
    )
    args = {"old": old_code, "new": new_code}
    cr.execute(
        """SELECT c.table_name, c.column_name, c.data_type
        FROM information_schema.columns c
        JOIN information_schema.tables t
            ON t.table_schema = c.table_schema AND t.table_name = c.table_name
        WHERE c.table_schema = current_schema() AND t.table_type = 'BASE TABLE'
            AND c.data_type IN ('character varying', 'text', 'jsonb')
        """
    )
    jsonb_columns = set()
    for table, column, data_type in cr.fetchall():
        if data_type == "jsonb":
            jsonb_columns.add((table, column))
        elif re.search(r"(^|_)lang(_code)?$", column) and table != "res_lang":
            openupgrade.logged_query(
                cr,
                sql.SQL("UPDATE {t} SET {c} = %(new)s WHERE {c} = %(old)s").format(
                    t=sql.Identifier(table), c=sql.Identifier(column)
                ),
                args,
                skip_no_result=True,
            )
    openupgrade.logged_query(
        cr,
        """UPDATE ir_default SET json_value = %(new_json)s
        WHERE json_value = %(old_json)s
            AND field_id IN (SELECT id FROM ir_model_fields WHERE name = 'lang')""",
        {"old_json": f'"{old_code}"', "new_json": f'"{new_code}"'},
        skip_no_result=True,
    )
    cr.execute(
        """SELECT model, name FROM ir_model_fields
        WHERE translate AND store AND ttype IN ('char', 'text', 'html')"""
    )
    translated = {}
    for model, field in cr.fetchall():
        table = openupgrade.get_model2table(model)
        if (table, field) in jsonb_columns:
            translated.setdefault(table, set()).add(field)
    for table, fields in sorted(translated.items()):
        # The value already stored under the new code, if any, wins
        openupgrade.logged_query(
            cr,
            sql.SQL("UPDATE {t} SET {sets} WHERE {where}").format(
                t=sql.Identifier(table),
                sets=sql.SQL(", ").join(
                    sql.SQL(
                        "{c} = CASE WHEN {c} ? %(old)s THEN jsonb_build_object("
                        "%(new)s, {c} -> %(old)s) || ({c} - %(old)s) ELSE {c} END"
                    ).format(c=sql.Identifier(f))
                    for f in sorted(fields)
                ),
                where=sql.SQL(" OR ").join(
                    sql.SQL("{c} ? %(old)s").format(c=sql.Identifier(f))
                    for f in sorted(fields)
                ),
            ),
            args,
            skip_no_result=True,
        )


def _fix_company_layout_background(cr):
    """
    res.company#layout_background has lost the geometric option
    """
    openupgrade.logged_query(
        cr,
        "UPDATE res_company SET layout_background='Blank' "
        "WHERE layout_background='Geometric'",
    )


@openupgrade.migrate(use_env=False)
def migrate(cr, version):
    openupgrade.logged_query(
        cr,
        f"""
        CREATE TABLE {openupgrade.get_legacy_name("ir_module_module")
            } AS (SELECT name, state FROM ir_module_module);
        """,
    )
    openupgrade.update_module_names(
        cr, renamed_modules.items(), environment_namespec=True
    )
    openupgrade.update_module_names(
        cr, merged_modules.items(), merge_modules=True, environment_namespec=True
    )
    openupgrade.clean_transient_models(cr)
    openupgrade.rename_xmlids(cr, _renamed_xmlids)
    openupgrade.copy_columns(
        cr,
        {"ir_act_window_view": [("view_mode", None, None)]},
    )
    old_column = openupgrade.get_legacy_name("view_mode")
    openupgrade.map_values(
        cr,
        old_column,
        "view_mode",
        [("tree", "list")],
        table="ir_act_window_view",
    )
    _fix_list_view_type(cr)
    _fix_list_view_mode(cr)
    _fix_serbian_res_lang_record(cr)
    _fix_company_layout_background(cr)
    # Crons created before 11.0 lack the XML ID of their server action,
    # referenced by the stock and mrp procurement menus since 18.0
    openupgrade.add_inherits_parent_xmlids(
        cr, "ir.cron", "ir.actions.server", "ir_actions_server_id"
    )
