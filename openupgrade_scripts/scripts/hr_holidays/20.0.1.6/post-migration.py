# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree

from openupgradelib import openupgrade

from odoo.tools.convert import convert_xml_import


def _load_leave_defaults(env):
    # Linked types get their policy from hr_leave_type. ORM updates to
    # count_days_as are forbidden once a type has approved requests.
    env.cr.execute(
        """
        SELECT d.module || '.' || d.name
          FROM ir_model_data d
          JOIN hr_work_entry_type w ON w.id = d.res_id
         WHERE d.model = 'hr.work.entry.type' AND d.module = 'hr_work_entry'
           AND NOT EXISTS (
               SELECT FROM hr_leave_type l WHERE l.openupgrade_type_id = w.id
           )
         UNION ALL
        SELECT d.module || '.' || d.name
          FROM ir_model_data d
          JOIN mail_activity_type a ON a.id = d.res_id
         WHERE d.model = 'mail.activity.type' AND d.module = 'hr_holidays'
        """
    )
    available = {row[0] for row in env.cr.fetchall()}
    path = Path(__file__).with_name("noupdate_changes.xml")
    root = ElementTree.parse(path).getroot()
    for record in list(root):
        xmlid = record.get("id")
        if "." not in xmlid:
            xmlid = f"hr_holidays.{xmlid}"
        if xmlid not in available:
            root.remove(record)
            continue
        # Avoid replacing existing payroll and display settings.
        for field in list(record):
            if field.get("name") in {
                "code",
                "country_id",
                "name",
                "color",
                "sequence",
                "resource_calendar_selectable",
            }:
                record.remove(field)
        if not len(record):
            root.remove(record)
    if len(root):
        stream = BytesIO(ElementTree.tostring(root))
        stream.name = str(path)
        convert_xml_import(env, "hr_holidays", stream, noupdate=True)


@openupgrade.migrate()
def migrate(env, version):
    # hr_holidays has now added its fields to hr_work_entry_type.
    # Convert OCA/hr_holidays_natural_period while copying the leave policy.
    openupgrade.logged_query(
        env.cr,
        """
        UPDATE hr_work_entry_type w
           SET request_unit = CASE l.request_unit
                   WHEN 'natural_day' THEN 'day'
                   WHEN 'natural_day_half_day' THEN 'half_day'
                   ELSE l.request_unit
               END,
               count_days_as = CASE
                   WHEN l.request_unit IN ('natural_day', 'natural_day_half_day')
                   THEN 'calendar' ELSE 'working'
               END,
               unit_of_measure = CASE WHEN l.request_unit = 'hour'
                                      THEN 'hour' ELSE 'day' END,
               time_off_selectable = true,
               name = l.name,
               active = l.active,
               sequence = l.sequence,
               color = l.color,
               count_as = CASE WHEN l.time_type = 'other' THEN 'working_time'
                               ELSE 'absence' END,
               resource_calendar_selectable = COALESCE(l.time_type = 'other', false),
               create_calendar_meeting = l.create_calendar_meeting,
               hide_on_dashboard = l.hide_on_dashboard,
               leave_validation_type = l.leave_validation_type,
               requires_allocation = l.requires_allocation,
               employee_requests = l.employee_requests,
               allocation_validation_type = l.allocation_validation_type,
               unpaid = l.unpaid,
               include_public_holidays_in_duration =
                   l.include_public_holidays_in_duration,
               leave_notif_subtype_id = l.leave_notif_subtype_id,
               allocation_notif_subtype_id = l.allocation_notif_subtype_id,
               support_document = l.support_document,
               allow_request_on_top = l.allow_request_on_top,
               elligible_for_accrual_rate = l.elligible_for_accrual_rate,
               allows_negative = l.allows_negative,
               max_allowed_negative = l.max_allowed_negative
          FROM hr_leave_type l
         WHERE w.id = l.openupgrade_type_id
        """,
    )
    env.invalidate_all()
    _load_leave_defaults(env)
