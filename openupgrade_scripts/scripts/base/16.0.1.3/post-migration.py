# Copyright 2023 Hunki Enterprises BV (https://hunki-enterprises.com)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from openupgradelib import openupgrade, openupgrade_160

from odoo.tools import column_exists
from odoo.tools.translate import _get_translation_upgrade_queries


def update_view_arch_translations(env):
    """Rebuild the translated XML from the legacy view terms."""
    cr = env.cr
    legacy_table = openupgrade.table_exists(cr, "ir_translation")
    if not legacy_table and not openupgrade.table_exists(cr, "_ir_translation"):
        return

    # The Odoo converter reads _ir_translation. Expose the OpenUpgrade
    # source under that name for this call, without modifying legacy rows.
    if legacy_table:
        cr.execute(
            """
            CREATE TEMP TABLE _ir_translation ON COMMIT DROP AS
            SELECT type, name, state, res_id, lang, src, value
            FROM ir_translation
            WHERE type = 'model_terms' AND name = 'ir.ui.view,arch_db'
                AND state = 'translated'
            """
        )
    views = env["ir.ui.view"]
    views.flush_model(["arch_db"])
    field = views._fields["arch_db"]
    queries, _cleanup_queries = _get_translation_upgrade_queries(cr, field)
    for query in queries:
        openupgrade.logged_query(cr, query)
    if legacy_table:
        cr.execute("DROP TABLE pg_temp._ir_translation")
    views.invalidate_model(["arch_db"], flush=False)


def update_ir_actions_translations(env):
    """Rebuild the translations of the name and help of ir.actions.* models.

    Those columns are inherited from ir.actions.actions, so the pre-migration excludes
    them from the generic translation migration; the ORM converts them to jsonb
    keeping only the en_US value when base is set up. Restore the other languages from
    the ir_translation rows here, as the migration queries need the models registered.
    """
    fields_spec = [
        (model_name, field_name)
        for model_name in (
            "ir.actions.act_window",
            "ir.actions.act_url",
            "ir.actions.server",
            "ir.actions.client",
            "ir.actions.report",
        )
        for field_name in ("name", "help")
        if model_name in env
        and field_name in env[model_name]._fields
        and env[model_name]._fields[field_name].translate
        and column_exists(env.cr, env[model_name]._table, field_name)
    ]
    openupgrade_160.migrate_translations_to_jsonb(env, fields_spec)


@openupgrade.migrate()
def migrate(env, version):
    openupgrade.load_data(env.cr, "base", "16.0.1.3/noupdate_changes.xml")
    env.cr.execute(
        "UPDATE res_partner p SET company_registry=c.company_registry "
        "FROM res_company c WHERE c.partner_id=p.id"
    )
    update_ir_actions_translations(env)
    update_view_arch_translations(env)
