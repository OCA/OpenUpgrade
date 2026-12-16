env = locals().get("env")
provider = env.ref("delivery.payment_provider_cod")
# a cash on delivery provider in test mode, published: the noupdate changes of
# v20 (live, not published) must not override this
if provider.state != "test" or not provider.is_published:
    provider.write({"state": "test", "is_published": True})
env.cr.commit()
