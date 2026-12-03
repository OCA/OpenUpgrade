import re

from lxml import etree
from markupsafe import Markup
from openupgradelib import openupgrade


def extract_footer_copyright_company_name(env):
    """Replace Copyright content in the new v15 template so as not to lose
    content from previous versions if it has been customised, or directly put
    the company name if not customized (which is the previous value).
    """
    for website in env["website"].search([]):
        main_copyright_view = website.with_context(website_id=website.id).viewref(
            "website.footer_copyright_company_name"
        )
        main_copyright_arch = main_copyright_view.arch_db
        main_copyright_pattern = (
            r'<span class="o_footer_copyright_name mr-2">(.*?)<\/span>'
        )
        main_copyright_matches = re.findall(
            main_copyright_pattern,
            main_copyright_arch,
            re.DOTALL,
        )
        if main_copyright_matches:
            website_layout_view = website.with_context(website_id=website.id).viewref(
                "website.layout"
            )
            website_layout_arch = website_layout_view.arch_db or ""
            website_layout_pattern = (
                r'<span class="o_footer_copyright_name mr-2">(.*?)<\/span>'
            )
            website_layout_matches = re.findall(
                website_layout_pattern, website_layout_arch, re.DOTALL
            )
            new_arch = re.sub(
                main_copyright_pattern,
                (
                    website_layout_matches[0]
                    if website_layout_matches
                    else f'<span class="o_footer_copyright_name mr-2">'
                    f"Copyright © {Markup.escape(website.company_id.name)}</span>"
                ),
                main_copyright_arch,
            )
            main_copyright_view.with_context(website_id=website.id).arch = new_arch


def update_website_form_call(env):
    # Update website views containing calls to "/website_form/" to "/website/form/"
    views = env["ir.ui.view"].search([("arch_db", "like", 'action="/website_form/"')])
    for view in views:
        new_arch_db = view.arch_db.replace(
            'action="/website_form/"', 'action="/website/form/"'
        )
        view.write({"arch_db": new_arch_db})


# Static placeholder company shipped by the 15.0 "website.contactus" template.
CONTACTUS_DEMO_MARKERS = (
    "3575 Fake Buena Vista Avenue",
    "info@yourcompany.example.com",
)

# Replaces "website.company_description" (removed in 15.0): the same contact
# widget it rendered, so every line is conditional and the values follow the
# company of the website being rendered.
COMPANY_DESCRIPTION_BLOCK = """<t>
    <div t-field="res_company.partner_id" t-options='{
        "widget": "contact",
        "fields": ["name", "address", "phone", "mobile", "email"]}'/>
    <div t-if="res_company.street or res_company.city or res_company.zip">
        <i class="fa fa-map-marker fa-fw mr-2" role="img"
            aria-label="Address" title="Address"/>
        <a t-att-href="res_company.google_map_link()" target="_BLANK">Google Maps</a>
    </div>
</t>"""


def _is_demo_company_list(node):
    text = "".join(node.itertext())
    return any(marker in text for marker in CONTACTUS_DEMO_MARKERS)


def contactus_company_description_arch(arch):
    """Return ``arch`` with the company description made dynamic, or None
    when there is nothing to change.

    Two shapes are handled, the surrounding markup is kept as is:

    * ``<t t-call="website.company_description"/>`` (any view, e.g. a 14.0
      website specific copy of /contactus): the called template does not
      exist anymore, the call is replaced by the block.
    * the static placeholder ``<ul>`` of the 15.0 template, inside its
      ``col-lg-4`` column: replaced by the block, the column stays.
    """
    root = etree.fromstring(arch.encode("utf-8"))
    targets = root.xpath("//t[@t-call='website.company_description'][parent::*]")
    columns = root.xpath(
        "//div[contains(concat(' ', normalize-space(@class), ' '), ' col-lg-4 ')]"
    )
    for column in columns:
        targets += [ul for ul in column.xpath("./ul") if _is_demo_company_list(ul)]
    for target in targets:
        block = etree.fromstring(COMPANY_DESCRIPTION_BLOCK)
        # lxml drops the tail with the element: hand it over to the block
        block.tail = target.tail
        target.addprevious(block)
        target.getparent().remove(target)
    if not targets:
        return None
    return etree.tostring(root, encoding="unicode")


def update_contact_form_company_description(env):
    """Show the website company on /contactus instead of the 15.0 placeholder
    and repair the views still calling the removed company description.

    Views are edited in place with ``no_cow``: no website specific copy is
    created, so the generic page keeps following module updates.
    """
    view_model = env["ir.ui.view"].with_context(active_test=False)
    views = view_model.search(
        [
            "|",
            ("key", "=", "website.contactus"),
            ("arch_db", "like", "website.company_description"),
        ]
    )
    for view in views:
        new_arch = contactus_company_description_arch(view.arch_db)
        if new_arch:
            view.with_context(no_cow=True).write({"arch_db": new_arch})


def handle_domain_protocol(env):
    """We need to ensure the website protocol prefix to ensure each site correct
    redirection"""
    for website in env["website"].search([("domain", "!=", False)]):
        if website.domain.startswith("http"):
            continue
        website.domain = f"https://{website.domain.rstrip('/')}"


@openupgrade.migrate()
def migrate(env, version):
    openupgrade.logged_query(env.cr, "UPDATE website SET configurator_done = True")
    openupgrade.load_data(env.cr, "website", "15.0.1.0/noupdate_changes.xml")
    openupgrade.delete_records_safely_by_xml_id(env, ["website.action_website_edit"])
    update_website_form_call(env)
    extract_footer_copyright_company_name(env)
    update_contact_form_company_description(env)
    handle_domain_protocol(env)
