env = locals().get("env")
AccountTax = env["account.tax"]
AccountTax.create(
    {
        "name": "ou18 test tax with deprecated field",
        "amount_type": "code",
        "python_compute": "result = partner and 42 or 43",
    }
)
AccountTax.create(
    {
        "name": "ou18 test tax with statement",
        "amount_type": "code",
        "python_compute": "complicated_stuff = 42\nresult = complicated_stuff",
    }
)
AccountTax.create(
    {
        "name": "ou18 test tax to be migrated",
        "amount_type": "code",
        "python_compute": "result = base_amount * .42",
    }
)
AccountTax.create(
    {
        "name": "ou18 test tax with syntax error",
        "amount_type": "code",
        "python_compute": "result =",
    }
)
AccountTax.create(
    {
        "name": "ou18 test tax with record field",
        "amount_type": "code",
        "python_compute": "result = product.list_price * .42",
    }
)
AccountTax.create(
    {
        "name": "ou18 test tax with dotted path field",
        "amount_type": "code",
        "python_compute": "result = product.product_tmpl_id.list_price * .42",
    }
)

env.cr.commit()
