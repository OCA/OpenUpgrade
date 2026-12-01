# Copyright 2025 Hunki Enterprises BV
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from openupgradelib import openupgrade

from odoo.modules import get_module_path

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
    ISO code of Serbian (Cyrillic) has been changed
    """
    openupgrade.logged_query(
        cr, "UPDATE res_lang SET code='sr@Cyrl', iso_code='sr@Cyrl' WHERE code='sr_RS'"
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


def _delete_exclusions_of_modules_without_code(cr):
    """
    Exclusions are refreshed from the manifests of the modules with code only.
    Those of an installed module without code in this version would block the
    installation of the modules it excludes, for instance as new dependencies
    of upgraded modules.
    """
    cr.execute(
        """SELECT DISTINCT m.name FROM ir_module_module m
        JOIN ir_module_module_exclusion e ON e.module_id = m.id"""
    )
    names = tuple(
        name
        for (name,) in cr.fetchall()
        if not get_module_path(name, display_warning=False)
    )
    if names:
        openupgrade.logged_query(
            cr,
            """DELETE FROM ir_module_module_exclusion e USING ir_module_module m
            WHERE m.id = e.module_id AND m.name IN %s""",
            (names,),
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
    _delete_exclusions_of_modules_without_code(cr)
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
