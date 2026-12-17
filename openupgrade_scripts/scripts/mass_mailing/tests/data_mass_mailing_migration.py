env = locals().get("env")
Mailing = env["mailing.mailing"]
if not Mailing.search_count([("subject", "=", "OU20 favorite mailing")]):
    partner_model = env.ref("base.model_res_partner")
    mailing_filter = env["mailing.filter"].create(
        {
            "name": "OU20 filter",
            "mailing_model_id": partner_model.id,
            "mailing_domain": "[('id', '>', 0)]",
        }
    )
    Mailing.create(
        [
            {
                "subject": "OU20 favorite mailing",
                "body_arch": "<p>OU20 favorite body</p>",
                "body_html": "<p>OU20 favorite body</p>",
                "mailing_model_id": partner_model.id,
                "mailing_domain": "[('id', '>', 0)]",
                "mailing_filter_id": mailing_filter.id,
                "favorite": True,
            },
            {
                "subject": "OU20 empty favorite",
                "body_arch": "<p><br></p>",
                "body_html": "<p><br></p>",
                "mailing_model_id": partner_model.id,
                "favorite": True,
            },
            # the domain was changed by hand after choosing the filter
            {
                "subject": "OU20 changed filter domain",
                "mailing_model_id": partner_model.id,
                "mailing_domain": "[('id', '>', 1)]",
                "mailing_filter_id": mailing_filter.id,
            },
        ]
    )
    # a mailing whose own source and link tracker lead to its documents
    utm_mailing = Mailing.create(
        {"subject": "OU20 utm mailing", "mailing_model_id": partner_model.id}
    )
    env["link.tracker"].create(
        {
            "url": "https://ou20.example.com/mailing",
            "title": "OU20 mailing link",
            "mass_mailing_id": utm_mailing.id,
        }
    )
    if "crm.lead" in env:
        env["crm.lead"].create(
            {"name": "OU20 lead from mailing", "source_id": utm_mailing.source_id.id}
        )
    # a contact that opened, clicked and replied to a mailing
    contact = env["mailing.contact"].create(
        {"name": "OU20 trace contact", "email": "ou20.trace@example.com"}
    )
    env["mailing.trace"].create(
        [
            {
                "model": "mailing.contact",
                "res_id": contact.id,
                "mass_mailing_id": utm_mailing.id,
                "email": "ou20.trace@example.com",
                "open_datetime": "2025-03-01 10:00:00",
                "links_click_datetime": "2025-03-02 10:00:00",
            },
            {
                "model": "mailing.contact",
                "res_id": contact.id,
                "mass_mailing_id": utm_mailing.id,
                "email": "ou20.trace@example.com",
                "open_datetime": "2025-03-03 10:00:00",
                "reply_datetime": "2025-03-04 10:00:00",
            },
        ]
    )
env.cr.commit()
