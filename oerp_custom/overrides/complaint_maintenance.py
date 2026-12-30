"""Complaint Maintenance Registration (fleet_ms): Vehicle or Other Equipment.

fleet_ms is a third-party app, so the change lives here:

* ``Maintenance For`` (Vehicle / Other Equipment) picks which field shows.
* Vehicle -> the standard Fleet Vehicle field (mandatory, with its readings).
* Other Equipment -> an Equipment Register entry that has no Fleet Vehicle yet.
  Owned equipment is matched to Fleet Vehicle by asset (Fleet Vehicle.vehicle
  links the Asset), hired equipment by registration no (license plate).
* Without a vehicle, fleet_ms' submit would create a Fleet Meter Reading with
  no vehicle, so the mixin skips that step for equipment.
"""

import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

DOCTYPE = "Complaint Maintenance Registration"
VEHICLE = "Vehicle"
EQUIPMENT = "Other Equipment"

IS_VEHICLE = f"eval:doc.custom_maintenance_for!='{EQUIPMENT}'"
IS_EQUIPMENT = f"eval:doc.custom_maintenance_for=='{EQUIPMENT}'"
IS_READING_VEHICLE = f"eval:doc.custom_reading_for!='{EQUIPMENT}'"
IS_READING_EQUIPMENT = f"eval:doc.custom_reading_for=='{EQUIPMENT}'"


def setup_complaint_maintenance_fields():
    """All fleet fields (CMR, Inspection, Job Card, Meter Reading, Asset Meter
    Type); safe to re-run. fleet_ms parts are skipped where it isn't installed."""
    setup_cmr_fields()
    setup_fleet_inspection_fields()
    setup_job_card_fields()
    setup_meter_reading_fields()
    setup_plan_assignment_fields()

    # hired equipment: status, location, custodian, Equipment Log (needs Meter Type above)
    from oerp_custom.overrides.equipment_register import setup_equipment_register_fields

    setup_equipment_register_fields()


def setup_cmr_fields():
    if not frappe.db.exists("DocType", DOCTYPE):
        return

    create_custom_fields(
        {
            DOCTYPE: [
                {
                    "fieldname": "custom_maintenance_for",
                    "label": "Maintenance For",
                    "fieldtype": "Select",
                    "options": f"{VEHICLE}\n{EQUIPMENT}",
                    "default": VEHICLE,
                    "reqd": 1,
                    "in_list_view": 1,
                    "in_standard_filter": 1,
                    "insert_after": "naming_series",
                },
                {
                    "fieldname": "custom_equipment",
                    "label": "Equipment",
                    "fieldtype": "Link",
                    "options": "Equipment Register",
                    "insert_after": "vehicle",
                    "depends_on": IS_EQUIPMENT,
                    "mandatory_depends_on": IS_EQUIPMENT,
                    "in_standard_filter": 1,
                },
                {
                    "fieldname": "custom_equipment_name",
                    "label": "Equipment Name",
                    "fieldtype": "Data",
                    "fetch_from": "custom_equipment.equipment_name",
                    "read_only": 1,
                    "in_list_view": 1,
                    "insert_after": "custom_equipment",
                    "depends_on": IS_EQUIPMENT,
                },
                {
                    "fieldname": "custom_equipment_source",
                    "label": "Equipment Source",
                    "fieldtype": "Data",
                    "fetch_from": "custom_equipment.equipment_source",
                    "read_only": 1,
                    "insert_after": "custom_equipment_name",
                    "depends_on": IS_EQUIPMENT,
                },
                {
                    "fieldname": "custom_equipment_reg_no",
                    "label": "Registration No",
                    "fieldtype": "Data",
                    "fetch_from": "custom_equipment.reg_no",
                    "read_only": 1,
                    "insert_after": "custom_equipment_source",
                    "depends_on": IS_EQUIPMENT,
                },
            ]
        },
        update=True,
    )

    def prop(field, prop_name, value, ptype):
        make_property_setter(
            DOCTYPE, field, prop_name, value, ptype, validate_fields_for_doctype=False
        )

    prop("vehcile_details", "label", "Vehicle / Equipment Details", "Data")
    for field in ("vehicle", "fleet_id", "location"):
        prop(field, "depends_on", IS_VEHICLE, "Data")
    prop("vehicle", "mandatory_depends_on", IS_VEHICLE, "Data")
    # meter readings stay visible for equipment (pumps, etc. have hours) but
    # are only mandatory for vehicles
    prop("current_reading", "reqd", "0", "Check")
    prop("current_reading", "mandatory_depends_on", IS_VEHICLE, "Data")

    # existing registrations are all vehicle ones
    frappe.db.sql(
        f"""update `tab{DOCTYPE}` set custom_maintenance_for=%s
        where ifnull(custom_maintenance_for, '')=''""",
        VEHICLE,
    )
    frappe.clear_cache(doctype=DOCTYPE)


INSPECTION = "Fleet Inspection"


def setup_fleet_inspection_fields():
    """Fleet Inspection: vehicle / equipment details fetched from the CMR (complaint_id)."""
    if not frappe.db.exists("DocType", INSPECTION):
        return

    def fetched(fieldname, label, fieldtype, source, insert_after, **extra):
        return {
            "fieldname": fieldname,
            "label": label,
            "fieldtype": fieldtype,
            "fetch_from": f"complaint_id.{source}",
            "read_only": 1,
            "insert_after": insert_after,
            **extra,
        }

    create_custom_fields(
        {
            INSPECTION: [
                fetched(
                    "custom_maintenance_for", "Maintenance For", "Data",
                    "custom_maintenance_for", "complaint_id", in_list_view=1,
                ),
                fetched(
                    "custom_equipment", "Equipment", "Link", "custom_equipment",
                    "custom_maintenance_for", options="Equipment Register",
                    depends_on=IS_EQUIPMENT, in_standard_filter=1,
                ),
                fetched(
                    "custom_equipment_name", "Equipment Name", "Data",
                    "custom_equipment_name", "custom_equipment",
                    depends_on=IS_EQUIPMENT, in_list_view=1,
                ),
                fetched(
                    "custom_equipment_source", "Equipment Source", "Data",
                    "custom_equipment_source", "custom_equipment_name",
                    depends_on=IS_EQUIPMENT,
                ),
                fetched(
                    "custom_equipment_reg_no", "Registration No", "Data",
                    "custom_equipment_reg_no", "custom_equipment_source",
                    depends_on=IS_EQUIPMENT,
                ),
            ]
        },
        update=True,
    )
    for field in ("vehicle", "fleet_id", "location"):
        make_property_setter(
            INSPECTION, field, "depends_on", IS_VEHICLE, "Data",
            validate_fields_for_doctype=False,
        )

    # existing inspections: copy the type from their CMR
    frappe.db.sql(
        f"""update `tab{INSPECTION}` fi
        join `tab{DOCTYPE}` cmr on cmr.name = fi.complaint_id
        set fi.custom_maintenance_for = cmr.custom_maintenance_for,
            fi.custom_equipment = cmr.custom_equipment,
            fi.custom_equipment_name = cmr.custom_equipment_name,
            fi.custom_equipment_source = cmr.custom_equipment_source,
            fi.custom_equipment_reg_no = cmr.custom_equipment_reg_no
        where ifnull(fi.custom_maintenance_for, '') = ''"""
    )
    frappe.clear_cache(doctype=INSPECTION)


JOB_CARD = "Fleet MS Job Card"
EQUIPMENT_FIELDS = (
    "custom_maintenance_for",
    "custom_equipment",
    "custom_equipment_name",
    "custom_equipment_source",
    "custom_equipment_reg_no",
)
JOB_CARD_VEHICLE_FIELDS = ("vehicle", "fleet_id", "vehicle_no", "trailer_no")


def setup_job_card_fields():
    """Fleet MS Job Card: vehicle / equipment fetched from the Inspection.

    Direct work orders (no inspection) pick Vehicle or Equipment themselves, so
    Maintenance For / Equipment are only read-only when an inspection is set.
    """
    if not frappe.db.exists("DocType", JOB_CARD):
        return

    from_inspection = "eval:doc.inspection_id"

    def from_equipment(fieldname, label, source, insert_after, **extra):
        return {
            "fieldname": fieldname,
            "label": label,
            "fieldtype": "Data",
            "fetch_from": f"custom_equipment.{source}",
            "read_only": 1,
            "insert_after": insert_after,
            "depends_on": IS_EQUIPMENT,
            **extra,
        }

    create_custom_fields(
        {
            JOB_CARD: [
                {
                    "fieldname": "custom_maintenance_for",
                    "label": "Maintenance For",
                    "fieldtype": "Select",
                    "options": f"{VEHICLE}\n{EQUIPMENT}",
                    "default": VEHICLE,
                    "fetch_from": "inspection_id.custom_maintenance_for",
                    "read_only_depends_on": from_inspection,
                    "in_list_view": 1,
                    "in_standard_filter": 1,
                    "insert_after": "complaint_id",
                },
                {
                    "fieldname": "custom_equipment",
                    "label": "Equipment",
                    "fieldtype": "Link",
                    "options": "Equipment Register",
                    "fetch_from": "inspection_id.custom_equipment",
                    "read_only_depends_on": from_inspection,
                    "depends_on": IS_EQUIPMENT,
                    "mandatory_depends_on": IS_EQUIPMENT,
                    "in_standard_filter": 1,
                    "insert_after": "custom_maintenance_for",
                },
                from_equipment(
                    "custom_equipment_name", "Equipment Name", "equipment_name",
                    "custom_equipment", in_list_view=1,
                ),
                from_equipment(
                    "custom_equipment_source", "Equipment Source", "equipment_source",
                    "custom_equipment_name",
                ),
                from_equipment(
                    "custom_equipment_reg_no", "Registration No", "reg_no",
                    "custom_equipment_source",
                ),
            ]
        },
        update=True,
    )
    for field in JOB_CARD_VEHICLE_FIELDS:
        make_property_setter(
            JOB_CARD, field, "depends_on", IS_VEHICLE, "Data",
            validate_fields_for_doctype=False,
        )

    # existing job cards: from their inspection, else Vehicle
    frappe.db.sql(
        f"""update `tab{JOB_CARD}` jc
        join `tab{INSPECTION}` fi on fi.name = jc.inspection_id
        set jc.custom_maintenance_for = fi.custom_maintenance_for,
            jc.custom_equipment = fi.custom_equipment,
            jc.custom_equipment_name = fi.custom_equipment_name,
            jc.custom_equipment_source = fi.custom_equipment_source,
            jc.custom_equipment_reg_no = fi.custom_equipment_reg_no
        where ifnull(jc.custom_maintenance_for, '') = ''
          and ifnull(fi.custom_maintenance_for, '') != ''"""
    )
    frappe.db.sql(
        f"""update `tab{JOB_CARD}` set custom_maintenance_for=%s
        where ifnull(custom_maintenance_for, '')=''""",
        VEHICLE,
    )
    frappe.clear_cache(doctype=JOB_CARD)


METER_READING = "Fleet Meter Reading"
METER_TYPES = ("KM", "Hours")


def setup_meter_reading_fields():
    """Asset gets a Meter Type; Fleet Meter Reading is for a Vehicle or an
    Equipment and shows the meter type of its asset."""
    create_custom_fields(
        {
            "Asset": [
                {
                    "fieldname": "custom_meter_type",
                    "label": "Meter Type",
                    "fieldtype": "Select",
                    "options": "\n" + "\n".join(METER_TYPES),
                    "allow_on_submit": 1,
                    "insert_after": "custom_serial_no",
                    "description": "KM: odometer reading. Hours: hour meter reading.",
                }
            ]
        },
        update=True,
    )
    if frappe.db.exists("DocType", "Equipment Register"):
        create_custom_fields(
            {
                "Equipment Register": [
                    {
                        "fieldname": "custom_meter_type",
                        "label": "Meter Type",
                        "fieldtype": "Select",
                        "options": "\n" + "\n".join(METER_TYPES),
                        "insert_after": "reg_no",
                        # owned equipment takes it from its Asset
                        "depends_on": "eval:doc.equipment_source=='Hired'",
                        "in_list_view": 1,
                        "description": "KM: odometer reading. Hours: hour meter reading.",
                    }
                ]
            },
            update=True,
        )
    if not frappe.db.exists("DocType", METER_READING):
        return

    create_custom_fields(
        {
            METER_READING: [
                {
                    "fieldname": "custom_reading_for",
                    "label": "Reading For",
                    "fieldtype": "Select",
                    "options": f"{VEHICLE}\n{EQUIPMENT}",
                    "default": VEHICLE,
                    "reqd": 1,
                    "in_list_view": 1,
                    "in_standard_filter": 1,
                    "insert_after": "amended_from",
                },
                {
                    "fieldname": "custom_equipment",
                    "label": "Equipment",
                    "fieldtype": "Link",
                    "options": "Equipment Register",
                    "depends_on": IS_READING_EQUIPMENT,
                    "mandatory_depends_on": IS_READING_EQUIPMENT,
                    "in_standard_filter": 1,
                    "insert_after": "fleet_vehicle",
                },
                {
                    "fieldname": "custom_equipment_name",
                    "label": "Equipment Name",
                    "fieldtype": "Data",
                    "fetch_from": "custom_equipment.equipment_name",
                    "read_only": 1,
                    "in_list_view": 1,
                    "depends_on": IS_READING_EQUIPMENT,
                    "insert_after": "custom_equipment",
                },
                {
                    "fieldname": "custom_asset",
                    "label": "Asset",
                    "fieldtype": "Link",
                    "options": "Asset",
                    "read_only": 1,
                    "insert_after": "custom_equipment_name",
                },
                {
                    "fieldname": "custom_meter_type",
                    "label": "Meter Type",
                    "fieldtype": "Data",
                    "read_only": 1,
                    "in_list_view": 1,
                    "insert_after": "custom_asset",
                },
            ]
        },
        update=True,
    )
    make_property_setter(
        METER_READING, "fleet_vehicle", "depends_on", IS_READING_VEHICLE, "Data",
        validate_fields_for_doctype=False,
    )
    make_property_setter(
        METER_READING, "fleet_vehicle", "mandatory_depends_on", IS_READING_VEHICLE, "Data",
        validate_fields_for_doctype=False,
    )
    # Reading For first on the form
    frappe.clear_cache(doctype=METER_READING)
    order = [f.fieldname for f in frappe.get_meta(METER_READING).fields if f.fieldname != "custom_reading_for"]
    make_property_setter(
        METER_READING, None, "field_order", frappe.as_json(["custom_reading_for", *order]), "Data",
        for_doctype=True, validate_fields_for_doctype=False,
    )

    # existing readings are all vehicle ones
    frappe.db.sql(
        f"""update `tab{METER_READING}` mr
        left join `tabFleet Vehicle` fv on fv.name = mr.fleet_vehicle
        left join `tabAsset` a on a.name = fv.vehicle
        set mr.custom_reading_for = %s,
            mr.custom_asset = fv.vehicle,
            mr.custom_meter_type = a.custom_meter_type
        where ifnull(mr.custom_reading_for, '') = ''""",
        VEHICLE,
    )
    frappe.clear_cache(doctype=METER_READING)


def _equipment_with_fleet():
    """Equipment Register names that already have a (non-cancelled) Fleet Vehicle."""
    return set(
        frappe.db.sql_list(
            """
            select er.name
            from `tabEquipment Register` er
            where exists (
                select 1 from `tabFleet Vehicle` fv
                where fv.docstatus < 2
                  and (
                    (ifnull(er.asset, '') != '' and fv.vehicle = er.asset)
                    or (ifnull(er.reg_no, '') != '' and fv.license_plate = er.reg_no)
                  )
            )
            """
        )
    )


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def equipment_without_fleet_query(doctype, txt, searchfield, start, page_len, filters):
    txt = f"%{txt or ''}%"
    return frappe.db.sql(
        """
        select er.name, er.equipment_name, er.equipment_source, er.reg_no
        from `tabEquipment Register` er
        where er.disabled = 0
          and (er.name like %(txt)s or er.equipment_name like %(txt)s
               or ifnull(er.reg_no, '') like %(txt)s)
          and not exists (
            select 1 from `tabFleet Vehicle` fv
            where fv.docstatus < 2
              and (
                (ifnull(er.asset, '') != '' and fv.vehicle = er.asset)
                or (ifnull(er.reg_no, '') != '' and fv.license_plate = er.reg_no)
              )
          )
        order by er.equipment_name
        limit %(page_len)s offset %(start)s
        """,
        {"txt": txt, "start": int(start or 0), "page_len": int(page_len or 20)},
    )


def validate(doc, method=None):
    if (doc.get("custom_maintenance_for") or VEHICLE) == VEHICLE:
        doc.custom_maintenance_for = VEHICLE
        doc.custom_equipment = None
        doc.custom_equipment_name = doc.custom_equipment_source = doc.custom_equipment_reg_no = None
        if not doc.vehicle:
            frappe.throw(_("Please select the Vehicle."), title=_("Vehicle Required"))
        return

    doc.vehicle = None
    doc.fleet_id = doc.location = None
    _check_equipment(doc.get("custom_equipment"))


def _check_equipment(equipment):
    if not equipment:
        frappe.throw(_("Please select the Equipment."), title=_("Equipment Required"))
    if frappe.db.get_value("Equipment Register", equipment, "disabled"):
        frappe.throw(_("Equipment {0} is disabled.").format(equipment))
    if equipment in _equipment_with_fleet():
        frappe.throw(
            _("A Fleet Vehicle already exists for Equipment {0}. Choose Vehicle instead and pick that vehicle.").format(
                equipment
            ),
            title=_("Fleet Exists"),
        )


class ComplaintMaintenanceEquipmentMixin:
    def create_meter_readings(self):
        if self.vehicle:
            return super().create_meter_readings()
        # equipment: same reading fleet_ms logs for a vehicle, against the equipment
        if not (self.get("custom_equipment") and self.current_reading):
            return
        reading = frappe.get_doc(
            {
                "doctype": METER_READING,
                "custom_reading_for": EQUIPMENT,
                "custom_equipment": self.custom_equipment,
                "ref_doctype": self.doctype,
                "ref_name": self.name,
                "posting_date": frappe.utils.nowdate(),
                "previous_reading": self.previous_reading,
                "current_reading": self.current_reading,
            }
        )
        reading.insert()
        reading.submit()


def _meter_asset(reading_for, fleet_vehicle=None, equipment=None):
    if reading_for == EQUIPMENT:
        return equipment and frappe.db.get_value("Equipment Register", equipment, "asset")
    return fleet_vehicle and frappe.db.get_value("Fleet Vehicle", fleet_vehicle, "vehicle")


def _meter_type(reading_for, asset=None, equipment=None):
    """KM / Hours: the Asset's; hired equipment (no Asset) has it on the Equipment Register."""
    if asset:
        return frappe.db.get_value("Asset", asset, "custom_meter_type") or None
    if reading_for == EQUIPMENT and equipment:
        return frappe.db.get_value("Equipment Register", equipment, "custom_meter_type") or None
    return None


def _previous_reading(reading_for, fleet_vehicle=None, equipment=None, exclude=None):
    filters = {"docstatus": 1}
    if reading_for == EQUIPMENT:
        if not equipment:
            return 0
        filters.update(custom_reading_for=EQUIPMENT, custom_equipment=equipment)
    else:
        if not fleet_vehicle:
            return 0
        filters["fleet_vehicle"] = fleet_vehicle
    if exclude:
        filters["name"] = ("!=", exclude)
    last = frappe.get_all(
        METER_READING, filters=filters, fields=["current_reading"],
        order_by="posting_date desc, creation desc", limit=1,
    )
    return last[0].current_reading if last else 0


@frappe.whitelist()
def get_meter_details(reading_for=None, fleet_vehicle=None, equipment=None, exclude=None):
    """Asset, its meter type and the last submitted reading, for the form."""
    reading_for = reading_for or VEHICLE
    asset = _meter_asset(reading_for, fleet_vehicle, equipment)
    return {
        "asset": asset or None,
        "meter_type": _meter_type(reading_for, asset, equipment),
        "previous_reading": _previous_reading(reading_for, fleet_vehicle, equipment, exclude),
    }


def validate_meter_reading(doc, method=None):
    if (doc.get("custom_reading_for") or VEHICLE) == VEHICLE:
        doc.custom_reading_for = VEHICLE
        doc.custom_equipment = doc.custom_equipment_name = None
        if not doc.fleet_vehicle:
            frappe.throw(_("Please select the Fleet Vehicle."), title=_("Vehicle Required"))
    else:
        doc.fleet_vehicle = None
        if doc.is_new() and not doc.ref_doctype:
            # entered by hand: same rule as the CMR, equipment without a fleet
            _check_equipment(doc.get("custom_equipment"))
        elif not doc.get("custom_equipment"):
            frappe.throw(_("Please select the Equipment."), title=_("Equipment Required"))

    doc.custom_asset = _meter_asset(doc.custom_reading_for, doc.fleet_vehicle, doc.get("custom_equipment")) or None
    doc.custom_meter_type = _meter_type(doc.custom_reading_for, doc.custom_asset, doc.get("custom_equipment"))


def _fill_job_card_tasks(doc):
    """fleet_ms copies the Maintenance Plan's tasks (Fleet Notification > Accept) into the
    Fleet Task row's `task`, which the site has hidden; the visible column is the
    custom_tasks link. Show the plan's task there."""
    if not frappe.get_meta("Fleet Task").has_field("custom_tasks"):
        return
    for row in doc.get("task") or []:
        if row.get("custom_tasks"):
            continue
        task = row.get("task_name") or row.get("task")
        if task and frappe.db.exists("Maintanance Task", task):
            row.custom_tasks = task


def validate_job_card(doc, method=None):
    """Job Card takes Vehicle / Equipment from its Inspection; a Repair Inventory
    job card made from scrap items takes it from the job card it is based on."""
    _fill_job_card_tasks(doc)
    source = None
    if doc.get("inspection_id"):
        source = frappe.db.get_value(INSPECTION, doc.inspection_id, EQUIPMENT_FIELDS, as_dict=True)
    elif doc.get("based_on_job_card"):
        source = frappe.db.get_value(JOB_CARD, doc.based_on_job_card, EQUIPMENT_FIELDS, as_dict=True)
    else:
        # Fleet Notification > Accept passes the assignment as "maintenance_plan"
        # (not a Job Card field); keep it in the assignment link field
        assignment = doc.get("custom_maintenance_plan_assignment") or doc.get("maintenance_plan")
        if assignment and frappe.db.exists(PLAN_ASSIGNMENT, assignment):
            if doc.meta.has_field("custom_maintenance_plan_assignment") and not doc.get(
                "custom_maintenance_plan_assignment"
            ):
                doc.custom_maintenance_plan_assignment = assignment
            source = frappe.db.get_value(PLAN_ASSIGNMENT, assignment, EQUIPMENT_FIELDS, as_dict=True)
    if source and source.custom_maintenance_for:
        doc.update(source)

    if (doc.get("custom_maintenance_for") or VEHICLE) == VEHICLE:
        doc.custom_maintenance_for = VEHICLE
        for field in EQUIPMENT_FIELDS[1:]:
            doc.set(field, None)
        if not doc.vehicle:
            frappe.throw(_("Please select the Vehicle."), title=_("Vehicle Required"))
        return

    for field in JOB_CARD_VEHICLE_FIELDS:
        doc.set(field, None)
    if source and source.custom_maintenance_for:
        # already checked on the CMR / parent job card; a fleet created since
        # must not block the job card that is already under way
        if not doc.get("custom_equipment"):
            frappe.throw(_("Please select the Equipment."), title=_("Equipment Required"))
    else:
        _check_equipment(doc.get("custom_equipment"))
    # owned equipment: its asset (fleet_ms takes the company for scrap / repair
    # stock entries from it); hired equipment has none
    doc.asset = frappe.db.get_value("Equipment Register", doc.custom_equipment, "asset")


PLAN_ASSIGNMENT = "Fleet Maintenance Plan Assignment"
NOTIFICATION = "Fleet Notification"


def _equipment_detail_fields(insert_after, depends_on=IS_EQUIPMENT):
    """Equipment + the details fetched from Equipment Register."""
    fields, after = [], insert_after
    for fieldname, label, source, extra in (
        ("custom_equipment", "Equipment", None, {}),
        ("custom_equipment_name", "Equipment Name", "equipment_name", {"in_list_view": 1}),
        ("custom_equipment_source", "Equipment Source", "equipment_source", {}),
        ("custom_equipment_reg_no", "Registration No", "reg_no", {}),
    ):
        field = {"fieldname": fieldname, "label": label, "insert_after": after, "depends_on": depends_on, **extra}
        if source:
            field.update(fieldtype="Data", read_only=1, fetch_from=f"custom_equipment.{source}")
        else:
            field.update(fieldtype="Link", options="Equipment Register", in_standard_filter=1)
        fields.append(field)
        after = fieldname
    return fields


def _put_first(doctype, fieldname):
    frappe.clear_cache(doctype=doctype)
    order = [f.fieldname for f in frappe.get_meta(doctype).fields if f.fieldname != fieldname]
    make_property_setter(
        doctype, None, "field_order", frappe.as_json([fieldname, *order]), "Data",
        for_doctype=True, validate_fields_for_doctype=False,
    )


def setup_plan_assignment_fields():
    """Fleet Maintenance Plan Assignment for a Vehicle or an Equipment; the
    Fleet Notification it raises carries the same."""
    if not frappe.db.exists("DocType", PLAN_ASSIGNMENT):
        return

    equipment = _equipment_detail_fields("fleet_vehicle")
    equipment[0]["mandatory_depends_on"] = IS_EQUIPMENT
    create_custom_fields(
        {
            PLAN_ASSIGNMENT: [
                {
                    "fieldname": "custom_maintenance_for",
                    "label": "Maintenance For",
                    "fieldtype": "Select",
                    "options": f"{VEHICLE}\n{EQUIPMENT}",
                    "default": VEHICLE,
                    "reqd": 1,
                    "in_list_view": 1,
                    "in_standard_filter": 1,
                    "insert_after": "amended_from",
                },
                *equipment,
            ]
        },
        update=True,
    )
    for field, prop_name, value, ptype in (
        ("fleet_vehicle", "reqd", "0", "Check"),
        ("fleet_vehicle", "mandatory_depends_on", IS_VEHICLE, "Data"),
        ("fleet_vehicle", "depends_on", IS_VEHICLE, "Data"),
        ("license_plate", "depends_on", IS_VEHICLE, "Data"),
        ("make", "depends_on", IS_VEHICLE, "Data"),
    ):
        make_property_setter(PLAN_ASSIGNMENT, field, prop_name, value, ptype, validate_fields_for_doctype=False)
    _put_first(PLAN_ASSIGNMENT, "custom_maintenance_for")
    frappe.db.sql(
        f"""update `tab{PLAN_ASSIGNMENT}` set custom_maintenance_for=%s
        where ifnull(custom_maintenance_for, '')=''""",
        VEHICLE,
    )
    frappe.clear_cache(doctype=PLAN_ASSIGNMENT)

    if not frappe.db.exists("DocType", NOTIFICATION):
        return
    notification = _equipment_detail_fields("license_plate")
    for field in notification:
        field.update(read_only=1, fetch_from=f"fleet_maintenance_plan_no.{field['fieldname']}")
    create_custom_fields(
        {
            NOTIFICATION: [
                {
                    "fieldname": "custom_maintenance_for",
                    "label": "Maintenance For",
                    "fieldtype": "Data",
                    "read_only": 1,
                    "fetch_from": "fleet_maintenance_plan_no.custom_maintenance_for",
                    "in_list_view": 1,
                    "insert_after": "posting_date",
                },
                *notification,
            ]
        },
        update=True,
    )
    for field, prop_name, value, ptype in (
        ("fleet_vehicle", "reqd", "0", "Check"),
        ("fleet_vehicle", "mandatory_depends_on", IS_VEHICLE, "Data"),
        ("fleet_vehicle", "depends_on", IS_VEHICLE, "Data"),
        # the vehicle comes from the Maintenance Plan Assignment too
        ("fleet_vehicle", "fetch_from", "fleet_maintenance_plan_no.fleet_vehicle", "Small Text"),
        ("fleet_vehicle", "read_only_depends_on", "eval:doc.fleet_maintenance_plan_no", "Data"),
        ("license_plate", "depends_on", IS_VEHICLE, "Data"),
    ):
        make_property_setter(NOTIFICATION, field, prop_name, value, ptype, validate_fields_for_doctype=False)
    frappe.db.sql(
        f"""update `tab{NOTIFICATION}` set custom_maintenance_for=%s
        where ifnull(custom_maintenance_for, '')=''""",
        VEHICLE,
    )
    frappe.clear_cache(doctype=NOTIFICATION)


def validate_notification(doc, method=None):
    """Vehicle / Equipment always as on the Maintenance Plan Assignment."""
    if not doc.get("fleet_maintenance_plan_no"):
        return
    plan = frappe.db.get_value(
        PLAN_ASSIGNMENT, doc.fleet_maintenance_plan_no, ("fleet_vehicle", *EQUIPMENT_FIELDS), as_dict=True
    )
    if not plan:
        return
    plan.custom_maintenance_for = plan.custom_maintenance_for or VEHICLE
    if plan.custom_maintenance_for == VEHICLE:
        for field in EQUIPMENT_FIELDS[1:]:
            plan[field] = None
    else:
        plan.fleet_vehicle = None
        doc.license_plate = None
    doc.update(plan)
    if doc.fleet_vehicle:
        doc.license_plate = frappe.db.get_value("Fleet Vehicle", doc.fleet_vehicle, "license_plate")


def validate_plan_assignment(doc, method=None):
    if (doc.get("custom_maintenance_for") or VEHICLE) == VEHICLE:
        doc.custom_maintenance_for = VEHICLE
        for field in EQUIPMENT_FIELDS[1:]:
            doc.set(field, None)
        if not doc.fleet_vehicle:
            frappe.throw(_("Please select the Fleet Vehicle."), title=_("Vehicle Required"))
        return
    doc.fleet_vehicle = doc.license_plate = doc.make = None
    _check_equipment(doc.get("custom_equipment"))


class FleetMaintenancePlanAssignmentEquipmentMixin:
    """fleet_ms reads the vehicle's meter and raises Fleet Notifications for the
    vehicle; for equipment the same is done against the equipment."""

    def _is_equipment(self):
        return self.get("custom_maintenance_for") == EQUIPMENT

    def before_submit(self):
        if not self._is_equipment():
            return super().before_submit()
        # fleet_ms' checks, with the meter reading logged against the equipment
        flt = frappe.utils.flt
        if not self.consumption:
            return
        if flt(self.consumption) < 0:
            frappe.throw(_("Consumption cannot be negative"))
        if flt(self.previous_reading) < 0:
            frappe.throw(_("Previous Reading cannot be negative"))
        if not self.current_km_hr_reading:
            return
        current = flt(self.current_km_hr_reading)
        if flt(self.next_km_hr_due) < current:
            frappe.throw(_("Current Reading cannot be less than Next Due KM/HR Reading"))
        if current < flt(self.previous_reading):
            frappe.throw(_("Current Reading cannot be less than Previous Reading"))
        reading = frappe.get_doc(
            {
                "doctype": METER_READING,
                "custom_reading_for": EQUIPMENT,
                "custom_equipment": self.custom_equipment,
                "ref_doctype": self.doctype,
                "ref_name": self.name,
                "posting_date": frappe.utils.nowdate(),
                "previous_reading": self.previous_reading,
                "current_reading": current,
            }
        )
        reading.insert(ignore_permissions=True)
        reading.submit()

    def create_notification(self):
        if not self._is_equipment():
            return super().create_notification()
        # fleet_ms' get_previous_meter_reading(vehicle) fails without a vehicle
        # (it returns 0, then reads 0["previous_reading"]) and stops the daily run
        flt, getdate = frappe.utils.flt, frappe.utils.getdate
        if not (
            self.status == "Active"
            and self.docstatus == 1
            and getdate(self.end_date) >= getdate()
            and flt(self.next_km_hr_due) > 0
            and self.get("custom_equipment")
        ):
            return
        reading = _previous_reading(EQUIPMENT, equipment=self.custom_equipment)
        if flt(reading) >= flt(self.next_km_hr_due):
            self.create_a_notification(reading)

    def create_a_notification(self, reading=None):
        if not self._is_equipment():
            return super().create_a_notification(reading)
        flt = frappe.utils.flt
        due_km_hr = flt(reading) if reading else ""
        if frappe.db.exists(
            NOTIFICATION,
            {"custom_equipment": self.custom_equipment, "fleet_maintenance_plan_no": self.name, "due_km_hr": due_km_hr},
        ):
            return
        notification = frappe.get_doc(
            {
                "doctype": NOTIFICATION,
                "custom_maintenance_for": EQUIPMENT,
                **{f: self.get(f) for f in EQUIPMENT_FIELDS[1:]},
                "action": "Please Select an Action",
                "fleet_maintenance_plan_no": self.name,
                "fleet_maintenance_plan": self.maintenance_plan,
                "due_km_hr": due_km_hr,
                "km_hr_cycle": self.km_hr_cycle if reading else "",
                "posting_date": frappe.utils.nowdate(),
            }
        )
        notification.save()
        if notification.name and reading:
            self.db_set("next_km_hr_due", flt(reading) + flt(self.km_hr_cycle))
