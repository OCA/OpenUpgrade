# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from openupgradelib import openupgrade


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
               resource_calendar_selectable = (l.time_type = 'other'),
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
