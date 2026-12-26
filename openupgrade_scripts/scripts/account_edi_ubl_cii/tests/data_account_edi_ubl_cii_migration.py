import json

env = locals().get("env")
country_be = env.ref("base.be").id
partners = env["res.partner"].create(
    [
        {"name": f"OU20 routing {name}", "country_id": country_be, **vals}
        for name, vals in {
            "vat": {"vat": "BE0477472701"},
            "registry": {"company_registry": "0246.697.724"},
            "gln": {"vat": "BE0477472701"},
            "old scheme": {"vat": "BE0477472701"},
            "other number": {"vat": "BE0477472701"},
            "nothing": {},
            "dutch": {
                "country_id": env.ref("base.nl").id,
                "company_registry": "12345678",
            },
        }.items()
    ]
)
# entered by hand
for name, scheme, endpoint in (
    ("gln", "0088", "5412345000013"),
    ("old scheme", "9925", "BE0477472701"),
    ("other number", "0208", "0246697724"),
    ("dutch", "0106", "12345678"),
):
    partners.filtered(lambda p, name=name: p.name == f"OU20 routing {name}").write(
        {"peppol_eas": scheme, "peppol_endpoint": endpoint}
    )
env.flush_all()
env["ir.config_parameter"].set_param(
    "openupgrade_test.routing",
    json.dumps(
        {p.name: [p.peppol_eas or "", p.peppol_endpoint or ""] for p in partners}
    ),
)
env.cr.commit()
