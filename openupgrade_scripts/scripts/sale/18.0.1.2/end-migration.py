# Copyright 2025 ForgeFlow S.L. (https://www.forgeflow.com)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from openupgradelib import openupgrade


def _setup_property_downpayment_account(env):
    # "Copy" of sale _setup_property_downpayment_account
    for company in env.companies:
        if not company.chart_template or env["product.category"].with_company(
            company
        ).search_count(
            [("property_account_downpayment_categ_id", "!=", False)], limit=1
        ):
            continue
        # begin patch: avoid having errors for not loading l10n modules
        if not company.country_id.code:
            continue
        module_name = "l10n_" + company.country_id.code.lower()
        l10n_module = env["ir.module.module"].search(
            [
                ("name", "=", module_name),
                ("state", "=", "installed"),
            ]
        )
        if not l10n_module:
            continue
        # end patch
        template_data = (
            env["account.chart.template"]
            ._get_chart_template_data(company.chart_template)
            .get("template_data")
        )
        if template_data and template_data.get("property_account_downpayment_categ_id"):
            property_downpayment_account = env.ref(
                f'account.{company.id}_{template_data["property_account_downpayment_categ_id"]}',
                raise_if_not_found=False,
            )
            if property_downpayment_account:
                env["ir.default"].set(
                    "product.category",
                    "property_account_downpayment_categ_id",
                    property_downpayment_account.id,
                    company_id=company.id,
                )


def _normalize_empty_invoice_policy(env):
    """Give the empty invoicing policies the meaning they have in the source.

    ``invoice_policy`` is a plain stored field in 14.0/15.0 (without
    ``sale_invoice_policy``) and a stored computed one from 16.0 on, so an
    empty value reaches the destination database in both cases. It is an
    inconsistent value: ``qty_to_invoice`` uses the delivered quantity for
    every policy other than ``'order'``, while
    ``untaxed_amount_to_invoice`` uses the ordered quantity for anything but
    ``'delivery'``; the 16.0+ product compute then turns it into ``'order'``
    when it runs (on creation or on a ``type`` change). It is made explicit
    as ``'delivery'``: the open lines keep invoicing the delivered quantity
    and the amount follows the same quantity.

    The value of the products whose policy lives elsewhere (the
    ``sale_invoice_policy`` module: see the 15.0 hop script and the 16.0.3.0.0
    pre-migration of the module) is expected to be in the column already.
    """
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE product_template
        SET invoice_policy = 'delivery'
        WHERE invoice_policy IS NULL
        """,
    )
    env["product.template"].invalidate_model(["invoice_policy"])


def _recompute_invoicing_values(env):
    """Recompute the stored invoicing values of the open sale orders.

    These are stored computed fields, so the migration keeps the values of the
    source database while the invoice ``state``/``payment_state`` rewrites of
    the previous versions are done with SQL and do not trigger a recomputation:
    a fully delivered and invoiced line can still be shown as "to invoice".
    """
    line_model = env["sale.order.line"]
    line_fnames = (
        "qty_invoiced",
        "untaxed_amount_invoiced",
        "qty_to_invoice",
        "untaxed_amount_to_invoice",
        "invoice_status",
    )
    # 'sale' also covers the orders migrated from the source 'done' state
    domain = [("state", "=", "sale"), ("display_type", "=", False)]
    limit = 10000
    offset = 0
    while True:
        lines = line_model.search(domain, offset=offset, limit=limit, order="id")
        if not lines:
            break
        for fname in line_fnames:
            env.add_to_compute(line_model._fields[fname], lines)
        lines._recompute_recordset(list(line_fnames))
        orders = lines.order_id
        env.add_to_compute(env["sale.order"]._fields["invoice_status"], orders)
        orders._recompute_recordset(["invoice_status"])
        env.flush_all()
        # release the cache of the batch: the offset paging below is stable
        # because neither `state` nor `display_type` is written here
        lines.invalidate_recordset(line_fnames)
        orders.invalidate_recordset(["invoice_status"])
        offset += limit


@openupgrade.migrate()
def migrate(env, version):
    _setup_property_downpayment_account(env)
    _normalize_empty_invoice_policy(env)
    _recompute_invoicing_values(env)
