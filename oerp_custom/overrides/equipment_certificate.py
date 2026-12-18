# Copyright (c) 2026, akshay and contributors
# For license information, please see license.txt

"""Equipment Certificate: expiry-date calculation, status, and the daily
expiry-notification job (see hooks.py's scheduler_events -> "daily").

One Equipment Certificate per equipment; each certificate (type, number, issue / expiry date,
status, attachment) is a row of its Certificates table (Equipment Certificate Detail). The
header Status is the most urgent row status and Next Expiry Date the earliest row expiry.
An Equipment Certificate Renewal updates the row of the renewed certificate type.

Expiry Date = Issue Date + Certificate Type's own Duration, in units of its
Frequency (Weekly/Monthly/Yearly) — only computed when Expiry Date is still
blank, so a manually-entered/overridden date is never clobbered.

Status is a straight function of today vs. Expiry Date — Expired if past,
Expiring Soon inside the advance-warning window, Active otherwise. Recomputed
on every Equipment Certificate save, and again daily by the notification job
(so a certificate nobody has opened in months still shows the right status).

No roles exist for this app, so the daily job notifies System Manager users
directly (Notification Log + a single digest email each) rather than a
Transport-specific role — reassign this once real roles are defined.
"""

import frappe
from frappe import _
from frappe.utils import add_days, add_months, add_years, cint, getdate, today

ADVANCE_WARNING_DAYS = 30


# ---------------------------------------------------------------------------
# Link field queries
# ---------------------------------------------------------------------------


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def equipment_query(doctype, txt, searchfield, start, page_len, filters):
	"""Only Items that are actually a real fleet unit -- either an owned
	Asset, or hired under a Hiring Contract with a Vehicle Number -- not
	just any stock/service Item. The 3rd column (shown as the dropdown's
	description line) previews the Registration No(s) this equipment is
	known under, since a hired Item can cover more than one truck.
	"""
	return frappe.db.sql(
		"""
		select i.name, i.item_name,
			(
				select group_concat(distinct hci.vehicle_number separator ', ')
				from `tabHiring Contract Item` hci
				where hci.equipment = i.name and ifnull(hci.vehicle_number, '') != ''
			)
		from `tabItem` i
		where i.name like %(txt)s
		and (
			i.name in (select item_code from `tabAsset` where docstatus < 2)
			or i.name in (
				select equipment from `tabHiring Contract Item`
				where ifnull(vehicle_number, '') != ''
			)
		)
		order by i.name
		limit %(start)s, %(page_len)s
		""",
		{"txt": f"%{txt}%", "start": cint(start), "page_len": cint(page_len)},
	)


@frappe.whitelist()
def get_vehicle_numbers(equipment):
	"""Distinct Registration No(s) this equipment is known under -- a hired
	Item can cover more than one physical unit (truck), each hired under its
	own Hiring Contract Item row with its own Registration No; an owned
	Asset normally has just the one (custom_vehicle_number).
	"""
	if not equipment:
		return []

	hired = frappe.get_all(
		"Hiring Contract Item",
		filters={"equipment": equipment, "vehicle_number": ("!=", "")},
		pluck="vehicle_number",
	)
	if hired:
		return sorted(set(hired))

	owned = frappe.get_all(
		"Asset",
		filters={"item_code": equipment, "docstatus": ("<", 2), "custom_vehicle_number": ("!=", "")},
		pluck="custom_vehicle_number",
	)
	return sorted(set(owned))


def compute_expiry_date(certificate_type, issue_date):
	if not (certificate_type and issue_date):
		return None

	master = frappe.db.get_value(
		"Equipment Certificate Master", certificate_type, ["frequency", "duration"], as_dict=True
	)
	if not master:
		return None

	duration = cint(master.duration) or 1
	issue = getdate(issue_date)

	if master.frequency == "Weekly":
		return add_days(issue, 7 * duration)
	if master.frequency == "Monthly":
		return add_months(issue, duration)
	if master.frequency == "Yearly":
		return add_years(issue, duration)
	return None


@frappe.whitelist()
def get_expiry_date(certificate_type, issue_date):
	return compute_expiry_date(certificate_type, issue_date)


def compute_status(expiry_date):
	if not expiry_date:
		return "Active"

	days_left = (getdate(expiry_date) - getdate(today())).days
	if days_left < 0:
		return "Expired"
	if days_left <= ADVANCE_WARNING_DAYS:
		return "Expiring Soon"
	return "Active"


STATUS_ORDER = {"Expired": 0, "Expiring Soon": 1, "Active": 2}


def set_overall_status(doc):
	"""Header Status / Next Expiry Date from the certificate rows."""
	rows = doc.get("certificates") or []
	doc.status = min((row.status or "Active" for row in rows), key=STATUS_ORDER.get, default="Active")
	dates = [getdate(row.expiry_date) for row in rows if row.expiry_date]
	doc.next_expiry_date = min(dates) if dates else None


@frappe.whitelist()
def get_certificates(equipment, vehicle_number=None):
	"""The equipment's certificate rows (Renewal form): {certificate, rows: [...]}.
	vehicle_number disambiguates when the same hired Item covers more than
	one truck (each truck has its own Equipment Certificate)."""
	frappe.has_permission("Equipment Certificate", "read", throw=True)
	name = frappe.db.get_value(
		"Equipment Certificate", {"equipment": equipment, "vehicle_number": vehicle_number or ""}
	)
	if not name:
		return {"certificate": None, "rows": []}
	rows = frappe.get_all(
		"Equipment Certificate Detail",
		filters={"parent": name, "parenttype": "Equipment Certificate"},
		fields=["name", "certificate_type", "certificate_number", "issue_date", "expiry_date", "status"],
		order_by="idx",
	)
	return {"certificate": name, "rows": rows}


def notify_expiring_certificates():
	"""Daily scheduled job. Refreshes every live Equipment Certificate's
	Status, then sends one digest Notification Log + email per System
	Manager user listing everything Expiring Soon or Expired. Runs every
	day regardless of whether yesterday's notification was seen, so a
	lapsed certificate keeps surfacing until it's actually renewed.
	"""
	rows = frappe.get_all(
		"Equipment Certificate Detail",
		filters={"parenttype": "Equipment Certificate"},
		fields=["name", "parent", "certificate_type", "expiry_date", "status"],
	)
	names = {d.name: d.equipment_name for d in frappe.get_all("Equipment Certificate", fields=["name", "equipment_name"])}

	due, changed = [], set()
	for row in rows:
		status = compute_status(row.expiry_date)
		if status != row.status:
			frappe.db.set_value("Equipment Certificate Detail", row.name, "status", status, update_modified=False)
			changed.add(row.parent)
		if status in ("Expiring Soon", "Expired"):
			row.equipment_name = names.get(row.parent)
			due.append((row, status))

	for name in changed:
		doc = frappe.get_doc("Equipment Certificate", name)
		set_overall_status(doc)
		doc.db_set({"status": doc.status, "next_expiry_date": doc.next_expiry_date}, update_modified=False)

	# Committed on its own, independent of whether notifying anyone below
	# succeeds — Status staying accurate shouldn't depend on mail working.
	frappe.db.commit()

	if not due:
		return

	recipients = _get_system_manager_users()
	for user in recipients:
		_notify_user(user, due)


def _get_system_manager_users():
	users = frappe.get_all(
		"Has Role", filters={"role": "System Manager", "parenttype": "User"}, pluck="parent"
	)
	return [
		u
		for u in users
		if u not in ("Administrator", "Guest") and frappe.db.get_value("User", u, "enabled")
	]


def _notify_user(user, due):
	"""Notification Log and email are independent channels — the in-app one
	needs nothing but the database, so a broken/unconfigured outgoing Email
	Account (or any other mail failure) must never take it down too, or
	silently stop the rest of the recipients from being notified on top of
	that. Each channel gets its own try/except and its own commit.
	"""
	lines = [
		_("{0} ({1}) for {2} — {3} on {4}").format(
			row.parent,
			row.certificate_type,
			row.equipment_name or row.parent,
			_("expires") if status == "Expiring Soon" else _("expired"),
			frappe.utils.formatdate(row.expiry_date),
		)
		for row, status in due
	]
	subject = _("{0} equipment certificate(s) need attention").format(len(due))
	message = "<br>".join(lines)

	try:
		frappe.get_doc(
			{
				"doctype": "Notification Log",
				"for_user": user,
				"subject": subject,
				"type": "Alert",
				"document_type": "Equipment Certificate",
				"document_name": due[0][0].parent,
			}
		).insert(ignore_permissions=True)
		frappe.db.commit()
	except Exception:
		frappe.db.rollback()
		frappe.log_error(title=f"Equipment Certificate Notification Log failed for {user}")

	email = frappe.db.get_value("User", user, "email")
	if not email:
		return
	try:
		frappe.sendmail(recipients=[email], subject=subject, message=message)
		frappe.db.commit()
	except Exception:
		frappe.db.rollback()
		frappe.log_error(title=f"Equipment Certificate email notification failed for {user}")


def migrate_to_table():
	"""One-off: the certificates made before the Certificates table (one document per certificate,
	its type / number / dates / attachment on the document) become rows of one Equipment
	Certificate per equipment. The extra documents are deleted after their renewals are pointed
	to the kept one. Run after reload-doc of Equipment Certificate Detail and Equipment Certificate
	(the old columns stay in the table, so they can still be read)."""
	columns = frappe.db.get_table_columns("Equipment Certificate")
	if "certificate_type" not in columns:
		print("Nothing to migrate: Equipment Certificate has no old certificate columns")
		return

	old = frappe.db.sql(
		"""select name, equipment, certificate_type, certificate_number, issue_date, expiry_date,
			{attachment} as attachment, remarks, creation
		from `tabEquipment Certificate`
		where ifnull(certificate_type, '') != ''
			and name not in (select parent from `tabEquipment Certificate Detail` where parenttype='Equipment Certificate')
		order by equipment, creation""".format(attachment="attachment" if "attachment" in columns else "null"),
		as_dict=True,
	)
	by_equipment = {}
	for d in old:
		by_equipment.setdefault(d.equipment, []).append(d)

	for equipment, certs in by_equipment.items():
		keep = certs[0].name  # the oldest document of the equipment is kept
		latest = {}  # certificate type -> the certificate with the latest expiry
		for c in certs:
			if c.certificate_type not in latest or str(c.expiry_date or "") >= str(latest[c.certificate_type].expiry_date or ""):
				latest[c.certificate_type] = c

		doc = frappe.get_doc("Equipment Certificate", keep)
		doc.set("certificates", [])
		notes = []
		for c in certs:
			if latest[c.certificate_type] is c:
				doc.append(
					"certificates",
					{
						"certificate_type": c.certificate_type,
						"certificate_number": c.certificate_number,
						"issue_date": c.issue_date,
						"expiry_date": c.expiry_date,
						"status": compute_status(c.expiry_date),
						"attachment": c.attachment,
						"remarks": c.remarks,
					},
				)
			else:
				notes.append(
					f"Earlier {c.certificate_type} {c.certificate_number or ''} {c.issue_date} - {c.expiry_date} ({c.name})"
					+ (f": {c.remarks}" if c.remarks else "")
				)
		# each certificate's remarks are on its row now; the header keeps the older duplicates
		doc.remarks = "\n".join(notes) or None
		set_overall_status(doc)
		doc.flags.ignore_validate = True
		doc.save(ignore_permissions=True)

		for c in certs:
			if c.name == keep:
				continue
			frappe.db.sql(
				"""update `tabEquipment Certificate Renewal Detail` set equipment_certificate=%s
				where equipment_certificate=%s""",
				(keep, c.name),
			)
			frappe.delete_doc("Equipment Certificate", c.name, ignore_permissions=True, force=True)
		print(f"{equipment}: {len(doc.certificates)} certificate(s) in {keep}" + (f", {len(notes)} older duplicate(s) noted in Remarks" if notes else ""))

	frappe.db.commit()
	print(f"Done: {len(old)} certificate document(s) of {len(by_equipment)} equipment")


@frappe.whitelist()
def get_equipment_register_details(equipment_register):
    if not equipment_register:
        return {}

    register = frappe.get_doc(
        "Equipment Register",
        equipment_register
    )

    register.check_permission("read")

    if register.disabled:
        frappe.throw(_("The selected equipment is disabled."))

    equipment = ""
    vehicle_number = ""

    if register.equipment_source == "Owned":
        asset = frappe.get_doc("Asset", register.asset)
        asset.check_permission("read")

        equipment = asset.item_code
        vehicle_number = asset.get("custom_vehicle_number") or ""

    elif register.equipment_source == "Hired":
        contract = frappe.get_doc(
            "Vendor Contract",
            register.vendor_contract
        )

        contract.check_permission("read")

        if (
            contract.docstatus != 1
            or contract.service_type != "Hiring"
            or contract.custom_contract_status != "Active"
        ):
            frappe.throw(_("The Hiring Vendor Contract is not active."))

        item = next(
            (
                row for row in contract.vendor_contract_items_table
                if row.name == register.vendor_contract_item
            ),
            None
        )

        if not item or not item.reg_no:
            frappe.throw(_("The selected hired equipment is not available."))

        equipment = item.item
        vehicle_number = item.reg_no

    else:
        frappe.throw(_("Invalid Equipment Source."))

    return {
        "equipment": equipment,
        "equipment_name": register.equipment_name,
        "vehicle_number": vehicle_number,
        "equipment_source": register.equipment_source
    }

@frappe.whitelist()
def get_certificate_for_renewal(equipment_certificate):
    doc = frappe.get_doc(
        "Equipment Certificate",
        equipment_certificate
    )

    doc.check_permission("read")

    return {
        "certificate": doc.name,
        "equipment": doc.equipment,
        "equipment_name": doc.equipment_name,
        "vehicle_number": doc.vehicle_number,
        "rows": [
            {
                "name": row.name,
                "certificate_type": row.certificate_type,
                "certificate_number": row.certificate_number,
                "issue_date": row.issue_date,
                "expiry_date": row.expiry_date,
                "status": row.status
            }
            for row in doc.certificates
        ]
    }