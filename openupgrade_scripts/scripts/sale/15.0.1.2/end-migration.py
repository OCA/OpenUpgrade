from openupgradelib import openupgrade


def _normalize_empty_invoice_policy(env):
    """Carry the real 14.0 invoicing policy into ``invoice_policy``.

    ``sale_invoice_policy`` makes ``invoice_policy`` a non stored field
    computed from ``product.template.default_invoice_policy``: its
    ``pre_init_hook`` copies the column into that field at install time and
    leaves the column untouched, so the column is stale for every product
    whose policy changed afterwards (and empty for the newest ones), while
    ``default_invoice_policy`` holds the real value. The module's own 16.0
    pre-migration does the same copy, but it only runs if the module is in
    the 15.0 -> 16.0 addons path: doing it here keeps the value correct for
    the following hops.

    Without the module, an empty ``invoice_policy`` means "invoice on
    delivered quantities" in 14.0 (the invoicing code invoices every value
    other than 'order' on the delivered quantity), while from 16.0 on the
    product compute turns an empty value into 'order' when it runs (on
    creation or on a ``type`` change). The legacy meaning is made explicit
    as 'delivery'.
    """
    if openupgrade.column_exists(env.cr, "product_template", "default_invoice_policy"):
        # the per-product value is the real one (an empty one was invoiced on
        # the delivered quantity): copy it as it is, whatever the selection
        openupgrade.logged_query(
            env.cr,
            """
            UPDATE product_template
            SET invoice_policy = COALESCE(default_invoice_policy, 'delivery')
            WHERE invoice_policy IS DISTINCT FROM
                  COALESCE(default_invoice_policy, 'delivery')
            """,
        )
        return
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE product_template
        SET invoice_policy = 'delivery'
        WHERE invoice_policy IS NULL
        """,
    )


@openupgrade.migrate()
def migrate(env, version):
    _normalize_empty_invoice_policy(env)
    all_sale_order_lines = env["sale.order.line"].search(
        [("product_packaging_id", "!=", False), ("state", "in", ["draft", "sent"])]
    )
    for line in all_sale_order_lines:
        line._onchange_suggest_packaging()
        line._onchange_update_product_packaging_qty()
