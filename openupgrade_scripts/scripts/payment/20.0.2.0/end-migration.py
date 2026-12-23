# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from collections import defaultdict

from openupgradelib import openupgrade
from psycopg2 import sql

from odoo import Command

_VIEW_FIELDS = (
    "redirect_form_view_id",
    "inline_form_view_id",
    "token_inline_form_view_id",
    "express_checkout_form_view_id",
)
_METHOD_FIELDS = (
    "sequence",
    "support_tokenization",
    "support_express_checkout",
    "support_manual_capture",
    "support_refund",
    "supported_country_ids",
    "supported_currency_ids",
)


def _restricting_references(cr, table):
    """Columns whose foreign key forbids deleting a row of ``table``."""
    cr.execute(
        """
        SELECT c.conrelid::regclass::text, a.attname
        FROM pg_constraint c
        JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = ANY(c.conkey)
        WHERE c.confrelid = %s::regclass
            AND c.contype = 'f'
            AND c.confdeltype IN ('r', 'a')
        """,
        (table,),
    )
    return cr.fetchall()


def _provider_groups(env):
    """
    Providers of installed modules updated in this run, grouped as copies of
    one another (same module, code and custom mode). The first provider with
    an xmlid is the one of the module data, the others are its copies (other
    companies, duplicates).
    """
    cr = env.cr
    # custom_mode comes with payment_custom
    custom_mode = (
        sql.SQL("pp.custom_mode")
        if openupgrade.column_exists(cr, "payment_provider", "custom_mode")
        else sql.SQL("NULL")
    )
    cr.execute(
        sql.SQL(
            """
        SELECT pp.id, im.name, pp.code, {custom_mode},
            EXISTS (
                SELECT 1 FROM ir_model_data imd
                WHERE imd.model = 'payment.provider' AND imd.res_id = pp.id
                    AND imd.module NOT IN ('__export__', '__import__')
            )
        FROM payment_provider pp
        JOIN ir_module_module im ON im.id = pp.module_id
        WHERE im.state = 'installed' AND im.name IN %s
        ORDER BY pp.id
        """
        ).format(custom_mode=custom_mode),
        (tuple(env.registry.updated_modules) or ("",),),
    )
    groups = defaultdict(list)
    for provider_id, module, code, custom_mode, has_xmlid in cr.fetchall():
        groups[(module, code, custom_mode)].append((not has_xmlid, provider_id))
    result = []
    for (module, _code, _mode), providers in groups.items():
        providers.sort()
        if providers[0][0]:
            continue  # no provider of the module data
        result.append((module, providers[0][1], [p for _x, p in providers[1:]]))
    return result


def _methods_of_module_data(env, module, main_id, copy_ids):
    """
    Methods of the provider of the module data: those v20 module data defines
    (an xmlid loaded in this run) and those it dropped (only an xmlid of the
    provider module, none loaded). If the provider did not serve a method in
    v19 but one of its copies did, the post-migration gave the xmlid to the
    record of the copy and the module data skipped it: the provider gets its
    own record (inactive, it did not offer the method) and the xmlid. Records
    of copies under a dropped xmlid count as dropped.
    """
    loaded = env.registry.loaded_xmlids
    Method = env["payment.method"].with_context(active_test=False)
    env.cr.execute(
        """
        SELECT pm.id, pm.provider_id, imd.id, imd.module,
            imd.module || '.' || imd.name, pm.primary_payment_method_id IS NULL
        FROM payment_method pm
        JOIN ir_model_data imd ON imd.model = 'payment.method' AND imd.res_id = pm.id
        WHERE pm.provider_id IN %s
        ORDER BY 6 DESC, pm.id
        """,
        ((main_id, *copy_ids),),
    )
    defined, dropped = set(), set()
    rows = env.cr.fetchall()
    main_codes = {m.code: m for m in Method.search([("provider_id", "=", main_id)])}
    for method_id, provider_id, imd_id, xmlid_module, xmlid, _primary in rows:
        if xmlid not in loaded:
            if xmlid_module == module:
                dropped.add(method_id)
            continue
        if provider_id != main_id:
            method = Method.browse(method_id)
            own = main_codes.get(method.code)
            if not own:
                primary_code = method.primary_payment_method_id.code
                own = method.copy(
                    {
                        "provider_id": main_id,
                        "active": False,
                        "primary_payment_method_id": main_codes.get(
                            primary_code, Method
                        ).id
                        if primary_code
                        else False,
                    }
                )
                main_codes[own.code] = own
            env.cr.execute(
                "UPDATE ir_model_data SET res_id = %s WHERE id = %s", (own.id, imd_id)
            )
            method_id = own.id
        defined.add(method_id)
    return defined, dropped


def _follow_provider(env, main, twin, reference, dropped_codes):
    """
    The copy ``twin`` follows ``main``: form views, structure and support of
    the methods of the same code, methods of the module data it lacks added
    (inactive). Returns the ids of its methods of dropped codes.
    """
    Method = env["payment.method"].with_context(active_test=False)
    # form views are technical, the copies use those of the module data
    vals = {f: main[f].id or None for f in _VIEW_FIELDS if twin[f] != main[f]}
    if vals:
        env.cr.execute(
            sql.SQL("UPDATE payment_provider SET {} WHERE id = %s").format(
                sql.SQL(", ").join(
                    sql.SQL("{} = %s").format(sql.Identifier(f)) for f in vals
                )
            ),
            (*vals.values(), twin.id),
        )
    by_code = {m.code: m for m in twin.payment_method_ids}
    dropped = {m.id for code, m in by_code.items() if code in dropped_codes}
    # primary methods first, their brands refer to them
    for code, ref in sorted(
        reference.items(), key=lambda item: bool(item[1].primary_payment_method_id)
    ):
        primary = Method
        if ref.primary_payment_method_id:
            primary = by_code.get(ref.primary_payment_method_id.code, Method)
        method = by_code.get(code)
        if not method:
            by_code[code] = ref.copy(
                {
                    "provider_id": twin.id,
                    "primary_payment_method_id": primary.id,
                    "active": False,
                }
            )
            continue
        vals = {
            f: [Command.set(ref[f].ids)] if f.endswith("_ids") else ref[f]
            for f in _METHOD_FIELDS
            if method[f] != ref[f]
        }
        if method.primary_payment_method_id != primary:
            vals["primary_payment_method_id"] = primary.id
        if vals:
            method.write(vals)
        if method.name != ref.name:
            env.cr.execute(
                "UPDATE payment_method SET name = ("
                "SELECT name FROM payment_method WHERE id = %s) WHERE id = %s",
                (ref.id, method.id),
            )
    return dropped


def _drop_methods(env, method_ids):
    """
    Delete the methods, or archive them if a transaction or token refers to
    them. Providers whose active primary methods are all gone get the default
    methods of their module, as on activation.
    """
    cr = env.cr
    Method = env["payment.method"].with_context(active_test=False)
    # the brands of a dropped primary method go with it, else deleting the primary
    # (primary_payment_method_id is set null) would make them primary methods
    method_ids = set(method_ids) | set(
        Method.search([("primary_payment_method_id", "in", list(method_ids))]).ids
    )
    dropped_offer = (
        Method.browse(method_ids)
        .filtered(lambda m: m.active and not m.primary_payment_method_id)
        .provider_id
    )
    conditions = [
        sql.SQL("EXISTS (SELECT 1 FROM {} r WHERE r.{} = pm.id)").format(
            sql.Identifier(ref_table), sql.Identifier(ref_column)
        )
        for ref_table, ref_column in _restricting_references(cr, "payment_method")
        if (ref_table, ref_column) != ("payment_method", "primary_payment_method_id")
    ]
    cr.execute(
        sql.SQL(
            "SELECT pm.id FROM payment_method pm WHERE pm.id IN %s AND ({})"
        ).format(sql.SQL(" OR ").join(conditions) if conditions else sql.SQL("FALSE")),
        (tuple(method_ids),),
    )
    referenced = tuple(row[0] for row in cr.fetchall())
    unreferenced = tuple(set(method_ids) - set(referenced))
    if referenced:
        # SQL: archiving through the ORM would archive the tokens as well
        openupgrade.logged_query(
            cr,
            "UPDATE payment_method SET active = FALSE WHERE id IN %s AND active",
            (referenced,),
        )
    if unreferenced:
        openupgrade.logged_query(
            cr,
            """
            DELETE FROM ir_attachment
            WHERE res_model = 'payment.method' AND res_id IN %s
            """,
            (unreferenced,),
        )
        openupgrade.logged_query(
            cr,
            "DELETE FROM ir_model_data WHERE model = 'payment.method' AND res_id IN %s",
            (unreferenced,),
        )
        openupgrade.logged_query(
            cr, "DELETE FROM payment_method WHERE id IN %s", (unreferenced,)
        )
    env.invalidate_all()
    # only providers that offered a dropped method: active ones (archived providers
    # offer nothing, also in v19) whose v19 primary method was active
    for provider in dropped_offer.exists().filtered("active"):
        if not provider.payment_method_ids.filtered(
            lambda m: m.active and not m.primary_payment_method_id
        ):
            provider._activate_default_pms()


def payment_method_module_data(env):
    """
    The post-migration gives every provider a record of each method it served
    in v19, under the xmlids of the provider module, and the noupdate changes
    of the provider modules align the records of the module data with v20.
    The provider modules of v20 dropped some of these methods (e.g. the card
    brands they do not process) and restructured others (e.g. card brands that
    became primary methods).

    - Methods of the provider of the module data that v20 module data no longer
      defines (an xmlid of the provider module, none loaded in this run) are
      deleted, or archived if a transaction or token refers to them.
    - The copies of a provider (other companies, duplicates) follow it as a
      v20 copy would: their methods of the same code get its structure and
      support fields, the methods it no longer has are deleted or archived,
      and the methods of the module data they lack are added, inactive like
      new methods of the module data. Their form views follow it as well.
    Active flags of existing methods are kept: a provider offers what it
    offered in v19, minus the methods v20 dropped. A provider whose active
    primary methods were all dropped (e.g. the one generic method of a
    provider whose v20 data splits it into card and mobile money) would offer
    nothing: it gets the default methods of its module, as on activation.
    """
    Method = env["payment.method"].with_context(active_test=False)
    Provider = env["payment.provider"].with_context(active_test=False)
    dropped_ids = set()
    for module, main_id, copy_ids in _provider_groups(env):
        defined, dropped = _methods_of_module_data(env, module, main_id, copy_ids)
        dropped_ids |= dropped
        main = Provider.browse(main_id)
        # codes dropped for any provider of the group: if only a copy served a
        # method in v19, the dropped xmlid sits on the record of that copy
        dropped_codes = {m.code for m in Method.browse(dropped)}
        reference = {m.code: m for m in Method.browse(defined)}
        for twin in Provider.browse(copy_ids):
            dropped_ids |= _follow_provider(env, main, twin, reference, dropped_codes)
    env.flush_all()
    env.invalidate_all()
    if dropped_ids:
        _drop_methods(env, dropped_ids)


def payment_crons(env):
    """
    The module data creates the crons of v20 inactive and leaves it to the
    providers to enable them. During an update that does not happen: the
    providers of modules still to be upgraded do not count for the
    post-processing cron, and the one confirming wire transfers is only
    enabled when a provider is set up. Without them, failed post-processings
    are not retried and paid wire transfers are not confirmed. Set both again
    now that all modules are loaded.

    The providers disabled in v19 are archived in v20 and count as well:
    unarchiving a provider does not enable the crons.
    """
    Provider = env["payment.provider"].with_context(active_test=False)
    Provider._toggle_post_processing_cron()
    # comes with account_payment_custom
    if hasattr(Provider, "_toggle_confirm_wire_transfer_transactions_cron"):
        Provider._toggle_confirm_wire_transfer_transactions_cron()


@openupgrade.migrate()
def migrate(env, version):
    payment_method_module_data(env)
    payment_crons(env)
