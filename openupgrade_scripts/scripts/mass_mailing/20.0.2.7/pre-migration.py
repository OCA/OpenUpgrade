# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from openupgradelib import openupgrade

# In v20 this xmlid is an ir.actions.server instead of an ir.actions.act_window.
# Loading the new record over the old one fails with "found record of
# different model", so the old window action has to go first.
_xmlids_model_changed = ["mass_mailing.mailing_list_merge_action"]


def delete_window_actions(env, xmlids):
    """
    Delete the v19 window action behind each xmlid. Only act while the xmlid
    still points to an ir.actions.act_window, so a second run leaves the new
    server action alone; a dangling xmlid is dropped as well.
    """
    for xmlid in xmlids:
        module, name = xmlid.split(".")
        env.cr.execute(
            """
            SELECT id, res_id FROM ir_model_data
            WHERE module = %s AND name = %s AND model = 'ir.actions.act_window'
            """,
            (module, name),
        )
        row = env.cr.fetchone()
        if not row:
            continue
        imd_id, res_id = row
        env["ir.actions.act_window"].browse(res_id).exists().unlink()
        openupgrade.logged_query(
            env.cr, "DELETE FROM ir_model_data WHERE id = %s", (imd_id,)
        )


@openupgrade.migrate()
def migrate(env, version):
    delete_window_actions(env, _xmlids_model_changed)
