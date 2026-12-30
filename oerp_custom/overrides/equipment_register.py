"""Hired equipment in the Equipment Register (doctype of oerp_projects, extended here).

* A Hiring Vendor Contract no longer needs the Reg No. Every item row of an Active Hiring
  contract gets a register ("HIR-<contract row>"), with or without a Reg No (oerp_projects
  itself only makes one for rows that have a Reg No: sync_hired_registers fills the gap).
* On the register the user enters Reg No, Meter Type, Location, Custodian and Mobilization
  Date, then sets the status to Mobilized (all five are needed for that).
* Only Mobilized equipment with a Reg No goes on an Equipment Timesheet or an Asset Movement.
* Every change to Reg No, Meter Type, Location, Custodian, Mobilization Date or Status is written
  to the Equipment Log (when, who, old / new value, justification or the Asset Movement). Changing
  a Reg No or Meter Type that was already set needs a justification.
* Once Mobilized, Location and Custodian change only through a submitted Asset Movement.
* A new Reg No is copied to the contract row (so oerp_projects' own re-sync keeps it) and to the
  contract's Blanket Order and Purchase Order rows (timesheets and receipts match on it).
"""

import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.custom.doctype.property_setter.property_setter import make_property_setter
from frappe.utils import cstr, now_datetime

DOCTYPE = "Equipment Register"
LOG_DOCTYPE = "Equipment Register Log"
HIRED = "Hired"
PENDING = "Pending Mobilization"
MOBILIZED = "Mobilized"
STATUSES = (PENDING, MOBILIZED)

# fieldname -> label; all are logged
LOGGED_FIELDS = {
	"reg_no": "Reg No",
	"custom_meter_type": "Meter Type",
	"custom_location": "Location",
	"custom_custodian": "Custodian",
	"custom_mobilization_date": "Mobilization Date",
	"custom_equipment_status": "Status",
}
# changing a value that was already set needs a justification
JUSTIFIED_FIELDS = ("reg_no", "custom_meter_type")
# once Mobilized: only through Asset Movement
MOVEMENT_FIELDS = ("custom_location", "custom_custodian")
# needed to mobilize
MOBILIZE_FIELDS = ("reg_no", "custom_meter_type", "custom_location", "custom_custodian", "custom_mobilization_date")

HIRED_ONLY = "eval:doc.equipment_source=='Hired'"


# ---------------------------------------------------------------------------
# Fields (after_migrate, via complaint_maintenance.setup_complaint_maintenance_fields)
# ---------------------------------------------------------------------------


def setup_equipment_register_fields():
	if not frappe.db.exists("DocType", DOCTYPE) or not frappe.db.exists("DocType", LOG_DOCTYPE):
		return
	first_time = not frappe.db.has_column(DOCTYPE, "custom_equipment_status")

	create_custom_fields(
		{
			DOCTYPE: [
				{
					"fieldname": "custom_hiring_section",
					"label": "Hired Equipment",
					"fieldtype": "Section Break",
					"insert_after": "disabled",
					"depends_on": HIRED_ONLY,
				},
				{
					"fieldname": "custom_equipment_status",
					"label": "Status",
					"fieldtype": "Select",
					"options": "\n".join(STATUSES),
					"default": PENDING,
					"insert_after": "custom_hiring_section",
					"in_list_view": 1,
					"in_standard_filter": 1,
					"description": "Mobilized needs Reg No, Meter Type, Location, Custodian and Mobilization Date. "
					"Only Mobilized equipment goes on Equipment Timesheets and Asset Movements.",
				},
				{
					"fieldname": "custom_mobilization_date",
					"label": "Mobilization Date",
					"fieldtype": "Date",
					"insert_after": "custom_equipment_status",
				},
				{
					"fieldname": "custom_column_break_hiring",
					"fieldtype": "Column Break",
					"insert_after": "custom_mobilization_date",
				},
				{
					"fieldname": "custom_location",
					"label": "Location",
					"fieldtype": "Link",
					"options": "Location",
					"insert_after": "custom_column_break_hiring",
					"in_standard_filter": 1,
					"description": "Once Mobilized, changed only through Asset Movement.",
				},
				{
					"fieldname": "custom_custodian",
					"label": "Custodian",
					"fieldtype": "Link",
					"options": "Employee",
					"insert_after": "custom_location",
					"description": "Once Mobilized, changed only through Asset Movement.",
				},
				{
					"fieldname": "custom_custodian_name",
					"label": "Custodian Name",
					"fieldtype": "Data",
					"fetch_from": "custom_custodian.employee_name",
					"read_only": 1,
					"insert_after": "custom_custodian",
				},
				{
					"fieldname": "custom_change_justification",
					"label": "Justification for Change",
					"fieldtype": "Small Text",
					"insert_after": "custom_custodian_name",
					"no_copy": 1,
					"description": "Needed when changing a Reg No or Meter Type that was already set. "
					"Goes into the Equipment Log on save.",
				},
				{
					"fieldname": "custom_log_section",
					"label": "Equipment Log",
					"fieldtype": "Section Break",
					"insert_after": "custom_change_justification",
					"depends_on": HIRED_ONLY,
					"collapsible": 1,
				},
				{
					"fieldname": "custom_equipment_log",
					"label": "Equipment Log",
					"fieldtype": "Table",
					"options": LOG_DOCTYPE,
					"insert_after": "custom_log_section",
					"read_only": 1,
					"no_copy": 1,
				},
			]
		},
		update=True,
	)
	# oerp_projects has every field read only; these are entered on the register now
	for fieldname in ("reg_no",):
		make_property_setter(DOCTYPE, fieldname, "read_only", 0, "Check", validate_fields_for_doctype=False)
	make_property_setter(DOCTYPE, "reg_no", "depends_on", "", "Data", validate_fields_for_doctype=False)

	if first_time:
		# hired equipment already in use (it has a Reg No) counts as mobilized
		frappe.db.sql(
			"""update `tabEquipment Register` set custom_equipment_status=%s
			where equipment_source=%s and ifnull(reg_no, '')!=''""",
			(MOBILIZED, HIRED),
		)
		frappe.db.sql(
			"""update `tabEquipment Register` set custom_equipment_status=%s
			where ifnull(custom_equipment_status, '')=''""",
			(PENDING,),
		)


# ---------------------------------------------------------------------------
# Equipment Register events
# ---------------------------------------------------------------------------


def validate(doc, method=None):
	if doc.get("equipment_source") != HIRED:
		return
	old = None if doc.is_new() else doc.get_doc_before_save()
	if not doc.get("custom_equipment_status"):
		doc.custom_equipment_status = PENDING
	doc.reg_no = cstr(doc.get("reg_no")).strip() or None

	from_movement = doc.flags.get("asset_movement")
	justification = cstr(doc.get("custom_change_justification")).strip()

	if old:
		_keep_log(doc, old)
		if cstr(old.get("reg_no")) != cstr(doc.reg_no):
			_validate_unique_reg_no(doc)

	changes = []
	for fieldname, label in LOGGED_FIELDS.items():
		before = old.get(fieldname) if old else None
		after = doc.get(fieldname)
		if cstr(before) == cstr(after):
			continue
		if old and fieldname in MOVEMENT_FIELDS and old.get("custom_equipment_status") == MOBILIZED and not from_movement:
			frappe.throw(
				_("{0} of mobilized equipment is changed only through an Asset Movement.").format(_(label)),
				title=_("Use Asset Movement"),
			)
		if fieldname in JUSTIFIED_FIELDS and before and not justification:
			frappe.throw(
				_("Enter the Justification for Change to change the {0} ({1} to {2}).").format(
					_(label), frappe.bold(before), frappe.bold(after or "-")
				),
				title=_("Justification Required"),
			)
		changes.append((label, before, after))

	if doc.custom_equipment_status == MOBILIZED:
		missing = [_(LOGGED_FIELDS[f]) for f in MOBILIZE_FIELDS if not doc.get(f)]
		if missing:
			frappe.throw(
				_("Enter {0} before setting the status to Mobilized.").format(", ".join(missing)),
				title=_("Not Ready to Mobilize"),
			)

	if old and cstr(old.get("reg_no")) != cstr(doc.reg_no):
		doc.flags.reg_no_changed = (old.get("reg_no"), doc.reg_no)
		doc.equipment_name = _equipment_name(doc)

	if changes:
		reference = from_movement or (None, None)
		for label, before, after in changes:
			doc.append(
				"custom_equipment_log",
				{
					"changed_on": now_datetime(),
					"changed_by": frappe.session.user,
					"field_label": label,
					"old_value": _display(before),
					"new_value": _display(after),
					"justification": justification or (_("Created") if not old else None),
					"reference_doctype": reference[0],
					"reference_name": reference[1],
				},
			)
	doc.custom_change_justification = None


def on_update(doc, method=None):
	change = doc.flags.get("reg_no_changed")
	if not change:
		return
	doc.flags.reg_no_changed = None
	propagate_reg_no(doc, *change)


def _keep_log(doc, old):
	"""The log is append-only: rows removed in the form come back."""
	old_rows = old.get("custom_equipment_log") or []
	current = doc.get("custom_equipment_log") or []
	names = {r.name for r in current}
	if all(r.name in names for r in old_rows):
		return
	old_names = {r.name for r in old_rows}
	doc.set(
		"custom_equipment_log",
		[r.as_dict() for r in old_rows] + [r.as_dict() for r in current if r.name not in old_names],
	)


def _validate_unique_reg_no(doc):
	if not doc.reg_no or doc.get("disabled"):
		return
	other = frappe.db.get_value(
		DOCTYPE,
		{"reg_no": doc.reg_no, "equipment_source": HIRED, "disabled": 0, "name": ("!=", doc.name or "")},
		["name", "equipment_name"],
		as_dict=True,
	)
	if other:
		frappe.throw(
			_("Reg No {0} is already on {1}.").format(frappe.bold(doc.reg_no), frappe.get_desk_link(DOCTYPE, other.name)),
			title=_("Duplicate Reg No"),
		)


def _display(value):
	if value in (None, ""):
		return ""
	return cstr(value)[:140]


def _equipment_name(doc):
	item_name = None
	if doc.get("vendor_contract_item"):
		item_name = frappe.db.get_value("Vendor Contract Items Table", doc.vendor_contract_item, ["item_name", "item"], as_dict=True)
		item_name = item_name and (item_name.item_name or item_name.item)
	if not item_name:
		item_name = cstr(doc.equipment_name).split(" - ", 1)[-1] if " - " in cstr(doc.equipment_name) else doc.equipment_name
	return f"{doc.reg_no} - {item_name}" if doc.reg_no else item_name


# ---------------------------------------------------------------------------
# Reg No: register -> contract row, Blanket Order row, Purchase Order rows
# ---------------------------------------------------------------------------


def propagate_reg_no(doc, old_reg, new_reg):
	row_name = doc.get("vendor_contract_item")
	if not row_name or not frappe.db.exists("Vendor Contract Items Table", row_name):
		return
	row = frappe.db.get_value(
		"Vendor Contract Items Table", row_name, ["name", "parent", "item", "idx"], as_dict=True
	)
	frappe.db.set_value("Vendor Contract Items Table", row_name, "reg_no", new_reg, update_modified=False)

	for bo_row in _blanket_order_rows(row, old_reg):
		frappe.db.set_value("Blanket Order Item", bo_row.name, "custom_reg_no", new_reg, update_modified=False)
		_update_po_rows(bo_row, old_reg, new_reg)


def _blanket_order_rows(vc_row, old_reg):
	"""Blanket Order Item rows made from this contract row: same item and the old Reg No; without an
	old Reg No, the row in the same position among the contract's rows of that item."""
	if not frappe.get_meta("Blanket Order").has_field("custom_vendor_contract"):
		return []
	orders = frappe.get_all(
		"Blanket Order", filters={"custom_vendor_contract": vc_row.parent, "docstatus": ("!=", 2)}, pluck="name"
	)
	if not orders:
		return []
	bo_rows = frappe.get_all(
		"Blanket Order Item",
		filters={"parent": ("in", orders), "item_code": vc_row.item},
		fields=["name", "parent", "idx", "custom_reg_no"],
		order_by="parent asc, idx asc",
	)
	if old_reg:
		return [r for r in bo_rows if cstr(r.custom_reg_no).strip().lower() == cstr(old_reg).strip().lower()]

	same_item = frappe.get_all(
		"Vendor Contract Items Table",
		filters={"parent": vc_row.parent, "parenttype": "Vendor Contract", "item": vc_row.item},
		fields=["name"],
		order_by="idx asc",
		pluck="name",
	)
	position = same_item.index(vc_row.name) if vc_row.name in same_item else -1
	result = []
	for order in orders:
		rows = [r for r in bo_rows if r.parent == order]
		if 0 <= position < len(rows) and not rows[position].custom_reg_no:
			result.append(rows[position])
	return result


def _update_po_rows(bo_row, old_reg, new_reg):
	meta = frappe.get_meta("Purchase Order Item")
	if not meta.has_field("custom_reg_no"):
		return
	filters = {"blanket_order": bo_row.parent, "docstatus": ("!=", 2)}
	if meta.has_field("custom_blanket_order_item"):
		rows = frappe.get_all("Purchase Order Item", filters={**filters, "custom_blanket_order_item": bo_row.name}, pluck="name")
	else:
		rows = []
	if not rows and old_reg:
		rows = frappe.get_all("Purchase Order Item", filters={**filters, "custom_reg_no": old_reg}, pluck="name")
	for name in rows:
		frappe.db.set_value("Purchase Order Item", name, "custom_reg_no", new_reg, update_modified=False)


# ---------------------------------------------------------------------------
# Vendor Contract: a register for every hired row, Reg No or not
# ---------------------------------------------------------------------------


def sync_hired_registers(contract, method=None):
	"""After oerp_projects' own sync (which skips rows without a Reg No): rows without a Reg No
	get their register too, enabled while the contract is an Active Hiring contract."""
	if not frappe.db.exists("DocType", DOCTYPE) or not frappe.db.exists("DocType", LOG_DOCTYPE):
		return
	if contract.docstatus != 1 or contract.get("service_type") != "Hiring":
		return
	if contract.meta.has_field("custom_contract_status") and contract.get("custom_contract_status") != "Active":
		return
	for row in contract.get("vendor_contract_items_table") or []:
		if not row.get("item") or row.get("reg_no"):
			continue  # rows with a Reg No: oerp_projects
		key = f"HIR-{row.name}"
		values = {
			"valid_from": contract.contract_start_date,
			"valid_to": contract.contract_end_date,
			"company": contract.company,
			"disabled": 0,
		}
		if frappe.db.exists(DOCTYPE, key):
			frappe.db.set_value(DOCTYPE, key, values)
			continue
		register = frappe.new_doc(DOCTYPE)
		register.update(
			{
				**values,
				"equipment_key": key,
				"equipment_name": row.get("item_name") or row.item,
				"equipment_source": HIRED,
				"vendor_contract": contract.name,
				"vendor_contract_item": row.name,
				"custom_equipment_status": PENDING,
			}
		)
		register.insert(ignore_permissions=True)


# ---------------------------------------------------------------------------
# Asset Movement: location and custodian of hired equipment
# ---------------------------------------------------------------------------


def apply_asset_movement(movement, cancel=False):
	"""Submitted movement: the register takes the row's target location / new custodian.
	Cancelled: back to the source location / old custodian."""
	if not movement.get("custom_is_hired_asset") or not frappe.db.exists("DocType", DOCTYPE):
		return
	if not frappe.db.has_column(DOCTYPE, "custom_location"):
		return
	for row in movement.get("custom_hired_items") or []:
		if not row.get("equipment_register"):
			continue
		location = row.get("source_location") if cancel else row.get("target_location")
		custodian = row.get("from_employee") if cancel else row.get("to_employee")
		register = frappe.get_doc(DOCTYPE, row.equipment_register)
		changed = False
		if location and register.get("custom_location") != location:
			register.custom_location = location
			changed = True
		if custodian and register.get("custom_custodian") != custodian:
			register.custom_custodian = custodian
			changed = True
		if not changed:
			continue
		register.flags.asset_movement = ("Asset Movement", movement.name)
		register.custom_change_justification = (
			_("Asset Movement {0} cancelled").format(movement.name) if cancel else _("Asset Movement {0}").format(movement.name)
		)
		register.flags.ignore_permissions = True
		register.save()


def is_mobilized(register):
	"""(ok, reason) for an Equipment Register name."""
	values = frappe.db.get_value(DOCTYPE, register, ["reg_no", "custom_equipment_status", "equipment_name"], as_dict=True)
	if not values:
		return False, _("{0} is not in the Equipment Register.").format(frappe.bold(register))
	if values.custom_equipment_status != MOBILIZED:
		return False, _("{0} is not Mobilized (status: {1}).").format(
			frappe.bold(values.equipment_name or register), values.custom_equipment_status or PENDING
		)
	if not values.reg_no:
		return False, _("{0} has no Reg No.").format(frappe.bold(values.equipment_name or register))
	return True, None


def has_status_field():
	return frappe.db.exists("DocType", DOCTYPE) and frappe.db.has_column(DOCTYPE, "custom_equipment_status")
