# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import importlib.util
from pathlib import Path

from openupgradelib import openupgrade

from odoo.cli import upgrade_code


def _class_to_icon():
    """
    Odoo's own conversion of icon classes to Material Symbols
    (odoo/upgrade_code/19.5-00-material-symbols-icons.py @20.0, with the mapping of
    odoo/upgrade_code/material_symbols_icons_mapping.py), as openupgrade_200 loads it
    """
    spec = importlib.util.spec_from_file_location(
        "openupgrade_auth_oauth_icon_upgrade_code",
        Path(upgrade_code.ROOT) / "upgrade_code" / "19.5-00-material-symbols-icons.py",
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module._class_to_icon


def auth_oauth_provider_icon(env):
    """
    v20 no longer loads Font Awesome; the login button shows the Material Symbols
    icon of the provider (`icon`, new, default 'login') with its CSS class
    (addons/web/views/webclient_templates.xml:241 @20.0). Convert the Font Awesome
    and Odoo icon classes of the providers with Odoo's mapping: the icon class goes
    to `icon`, the modifiers become their oi counterparts (the v19 default class
    'fa fa-fw fa-sign-in text-primary' gives the v20 default 'oi oi-fw text-primary'
    and the icon 'login'). Classes without a known icon are kept and reported. The
    shipped providers have their own classes and are not touched
    """
    class_to_icon = _class_to_icon()
    env.cr.execute("SELECT id, name, css_class FROM auth_oauth_provider")
    for provider_id, name, css_class in env.cr.fetchall():
        classes = (css_class or "").split()
        font_awesome = "fa" in classes or any(cls.startswith("fa-") for cls in classes)
        if not font_awesome and "oi" not in classes:
            continue
        converted = class_to_icon(css_class)
        if not converted:
            if not font_awesome:
                continue
            openupgrade.message(
                env.cr,
                "auth_oauth",
                "auth_oauth_provider",
                "css_class",
                "Provider %s keeps its CSS class %r, it has no known icon",
                name,
                css_class,
            )
            continue
        openupgrade.logged_query(
            env.cr,
            "UPDATE auth_oauth_provider SET css_class=%s, icon=%s WHERE id=%s",
            (converted[0], converted[1], provider_id),
        )


@openupgrade.migrate()
def migrate(env, version):
    auth_oauth_provider_icon(env)
