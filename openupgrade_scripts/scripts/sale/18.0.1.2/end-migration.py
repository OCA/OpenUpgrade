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


def _recompute_invoice_policy(env):
    """Apply the 18.0 rule for an empty invoicing policy (-> 'order').

    ``invoice_policy`` is a stored computed field, so the empty value of the
    source database is kept; 18.0 computes any value other than 'order' as
    "invoice on delivered quantities", which leaves a service that was invoiced
    but never delivered as "to invoice" (a negative ``qty_to_invoice``), while
    the core compute turns an empty policy into 'order'.
    """
    template_model = env["product.template"]
    templates = template_model.search([("invoice_policy", "=", False)])
    if templates:
        env.add_to_compute(template_model._fields["invoice_policy"], templates)
        templates._recompute_recordset(["invoice_policy"])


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
    _recompute_invoice_policy(env)
    _recompute_invoicing_values(env)
