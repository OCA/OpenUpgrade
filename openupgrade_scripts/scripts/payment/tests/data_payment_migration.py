from odoo import Command

env = locals().get("env")
# a 1x1 png
IMAGE = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGNgYGD4DwABBAEAwS2O"
    "UAAAAABJRU5ErkJggg=="
)
Method = env["payment.method"].with_context(active_test=False)
if not Method.search([("code", "=", "ou20card")]):
    Provider = env["payment.provider"].with_context(active_test=False)
    live = Provider.create({"name": "OU20 provider live", "code": "none"})
    test = Provider.create({"name": "OU20 provider test", "code": "none"})
    disabled = Provider.create({"name": "OU20 provider disabled", "code": "none"})
    Method.create(
        {
            "name": "OU20 method of a disabled provider",
            "code": "ou20off",
            "image": IMAGE,
            "active": True,
            "provider_ids": [Command.set(disabled.ids)],
        }
    )
    card = Method.create(
        {
            "name": "OU20 card",
            "code": "ou20card",
            "image": IMAGE,
            "active": True,
            "provider_ids": [Command.set((live | test).ids)],
        }
    )
    Method.create(
        {
            "name": "OU20 brand",
            "code": "ou20brand",
            "image": IMAGE,
            "active": True,
            "primary_payment_method_id": card.id,
        }
    )
    # a brand switched off by hand
    Method.create(
        {
            "name": "OU20 brand off",
            "code": "ou20brandoff",
            "image": IMAGE,
            "active": False,
            "primary_payment_method_id": card.id,
        }
    )
    partner = env["res.partner"].create({"name": "OU20 payment partner"})
    env.flush_all()
    env.cr.execute(
        "UPDATE payment_provider SET state = 'enabled' WHERE id = %s", (live.id,)
    )
    env.cr.execute(
        "UPDATE payment_provider SET state = 'test' WHERE id = %s", (test.id,)
    )
    env.invalidate_all()
    env["payment.transaction"].create(
        {
            "provider_id": test.id,
            "payment_method_id": card.id,
            "amount": 10.0,
            "currency_id": env.company.currency_id.id,
            "partner_id": partner.id,
            "reference": "OU20-TX-1",
        }
    )
env.cr.commit()
