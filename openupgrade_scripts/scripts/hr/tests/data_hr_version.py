env = locals().get("env")

old_department = env["hr.department"].create({"name": "OU hr version old department"})
new_department = env["hr.department"].create({"name": "OU hr version new department"})
old_job = env["hr.job"].create({"name": "OU hr version old job"})
new_job = env["hr.job"].create({"name": "OU hr version new job"})

# a contract without employee, which must not prevent versions for other employees
env["hr.contract"].create(
    {
        "name": "OU hr version contract without employee",
        "date_start": "2020-01-01",
        "wage": 1000,
    }
)
# employees without contract, one of them archived
env["hr.employee"].create({"name": "OU hr version employee without contract"})
env["hr.employee"].create(
    {"name": "OU hr version archived employee without contract", "active": False}
)
# an employee that changed department and job after its contracts were created
employee = env["hr.employee"].create(
    {
        "name": "OU hr version employee with contracts",
        "department_id": old_department.id,
        "job_id": old_job.id,
    }
)
env["hr.contract"].create(
    [
        {
            "name": "OU hr version past contract",
            "employee_id": employee.id,
            "department_id": old_department.id,
            "job_id": old_job.id,
            "date_start": "2020-01-01",
            "date_end": "2020-12-31",
            "state": "close",
            "wage": 1000,
        },
        {
            "name": "OU hr version current contract",
            "employee_id": employee.id,
            "department_id": old_department.id,
            "job_id": old_job.id,
            "date_start": "2021-01-01",
            "state": "open",
            "wage": 2000,
        },
    ]
)
employee.write({"department_id": new_department.id, "job_id": new_job.id})
# an employee whose latest contract is archived
employee = env["hr.employee"].create(
    {
        "name": "OU hr version employee with archived contract",
        "department_id": old_department.id,
        "job_id": old_job.id,
    }
)
env["hr.contract"].create(
    [
        {
            "name": "OU hr version active contract",
            "employee_id": employee.id,
            "department_id": old_department.id,
            "job_id": old_job.id,
            "date_start": "2020-01-01",
            "date_end": "2022-12-31",
            "state": "close",
            "wage": 1000,
        },
        {
            "name": "OU hr version archived contract",
            "employee_id": employee.id,
            "department_id": old_department.id,
            "job_id": old_job.id,
            "date_start": "2023-01-01",
            "state": "close",
            "wage": 2000,
            "active": False,
        },
    ]
)
employee.write({"department_id": new_department.id, "job_id": new_job.id})
env.cr.commit()
