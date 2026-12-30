# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from openupgradelib import openupgrade
from psycopg2 import sql

# l10n_latam_base is merged into account (base pre-migration moves its xmlids)
_latam_country_group_xmlids = ["account.latam", "l10n_latam_base.latam"]


def _country_group_used(env, group_id):
    """Whether a stored many2one or many2many field points to the group"""
    for model_name in env.registry:
        model = env[model_name]
        if model._abstract or model._transient or not model._auto:
            continue
        for field in model._fields.values():
            if (
                getattr(field, "comodel_name", None) != "res.country.group"
                or not field.store
                or field.company_dependent
            ):
                continue
            if field.type == "many2one":
                table, column = model._table, field.name
            elif field.type == "many2many":
                table, column = field.relation, field.column2
            else:
                continue
            env.cr.execute(
                sql.SQL("SELECT 1 FROM {} WHERE {} = %s LIMIT 1").format(
                    sql.Identifier(table), sql.Identifier(column)
                ),
                (group_id,),
            )
            if env.cr.fetchone():
                return True
    return False


def res_country_group_latam(env):
    """
    The LATAM country group of l10n_latam_base is obsolete noupdate data. Delete
    it unless a record uses it: deleting a used group empties the country
    group of fiscal positions or pricelists (ondelete set null), which then
    apply to every country. Run at the end, when all modules are loaded.
    """
    for xmlid in _latam_country_group_xmlids:
        group = env.ref(xmlid, raise_if_not_found=False)
        if not group or group._name != "res.country.group":
            continue
        if _country_group_used(env, group.id):
            openupgrade.logger.warning(
                "Country group %s is obsolete but still used, it is kept", xmlid
            )
            continue
        openupgrade.delete_records_safely_by_xml_id(env, [xmlid])


def account_payment_state_recompute(env):
    """
    v19 set a payment 'paid' at once when none of its liquidity accounts
    allowed reconciliation, and kept the residual amounts of such items at 0.
    v20 computes the state and the reconciliation status from the residual
    amounts, which the pre-migration has set. Recompute these payments, and
    the payments without a liquidity line, as v20 does; the SQL mapping of the
    pre-migration only holds for reconcilable liquidity lines. Done at the end,
    when the modules overriding these computations are loaded.
    """
    legacy = openupgrade.get_legacy_name("state")
    if not openupgrade.column_exists(env.cr, "account_payment", legacy):
        return
    env.cr.execute(
        sql.SQL(
            """
            SELECT p.id
            FROM account_payment p
            LEFT JOIN account_account oa ON oa.id = p.outstanding_account_id
            LEFT JOIN account_journal aj ON aj.id = p.journal_id
            WHERE p.{legacy} IN ('in_process', 'paid')
                AND p.move_id IS NOT NULL
                AND oa.account_type IS DISTINCT FROM 'asset_cash'
                AND NOT EXISTS (
                    SELECT 1
                    FROM account_move_line aml
                    JOIN account_account acc ON acc.id = aml.account_id
                    WHERE aml.move_id = p.move_id
                        AND acc.reconcile
                        AND (
                            aml.account_id = p.outstanding_account_id
                            OR aml.account_id = aj.default_account_id
                            OR aml.account_id IN (
                                SELECT pml.payment_account_id
                                FROM account_payment_method_line pml
                                WHERE pml.journal_id = p.journal_id
                            )
                        )
                )
            """
        ).format(legacy=sql.Identifier(legacy))
    )
    payments = env["account.payment"].browse([row[0] for row in env.cr.fetchall()])
    if not payments:
        return
    env.add_to_compute(payments._fields["state"], payments)
    env.flush_all()
    for field_name in ("is_matched", "is_reconciled"):
        env.add_to_compute(payments._fields[field_name], payments)
    env.flush_all()


@openupgrade.migrate()
def migrate(env, version):
    account_payment_state_recompute(env)
    res_country_group_latam(env)
