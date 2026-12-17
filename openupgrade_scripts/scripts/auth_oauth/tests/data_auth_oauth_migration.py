env = locals().get("env")
Provider = env["auth.oauth.provider"]
if not Provider.search_count([("name", "=like", "OU20 %")]):
    values = {
        "auth_endpoint": "https://ou20.example.com/authorize",
        "validation_endpoint": "https://ou20.example.com/userinfo",
        "body": "OU20 login",
    }
    # the default CSS class of v19, an own class, another Font Awesome icon and an
    # unknown Font Awesome icon
    Provider.create(
        [
            dict(values, name="OU20 default provider"),
            dict(values, name="OU20 custom provider", css_class="ou20_custom"),
            dict(values, name="OU20 github provider", css_class="fa fa-fw fa-github"),
            dict(values, name="OU20 unknown provider", css_class="fa fa-ou20-unknown"),
        ]
    )
env.cr.commit()
