# Copyright (c) 2026, akshay and contributors
# For license information, please see license.txt

"""Crew Transfer: a crew moves to another cost center for a period.

Linked Cost Center is the crew's own cost center (its Crew Formation's, or the one it returns to
when a transfer is in progress). Get Crew Details lists the crew's active employees and fleet.

On submit the transfer is Scheduled; from Transfer From to Transfer To the crew's cost center is
the Target Cost Center (In Progress), and after Transfer To it is back to the Linked Cost Center
(Completed). The daily job update_crew_transfers moves it on those dates; a transfer that starts
today or earlier moves on submit. Cancelling one in progress moves the crew back at once.

While transferred the crew is not available for other projects: a crew, or an employee / unit of
it, cannot be on two transfers whose periods overlap, and the crew's cost center cannot be changed
by hand during a transfer.
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cstr, formatdate, get_link_to_form, getdate, today

SCHEDULED = "Scheduled"
IN_PROGRESS = "In Progress"
COMPLETED = "Completed"
CANCELLED = "Cancelled"


class CrewTransfer(Document):
	def validate(self):
		self.status = "Draft"
		crew = frappe.db.get_value(
			"Crew Formation", self.crew, ["crew_name", "company", "status", "cost_center"], as_dict=True
		)
		if not crew:
			frappe.throw(_("Crew {0} not found.").format(self.crew))
		if crew.status != "Active":
			frappe.throw(_("Crew {0} is Inactive.").format(frappe.bold(crew.crew_name)))
		self.crew_name, self.company = crew.crew_name, crew.company
		self.current_cost_center = get_home_cost_center(self.crew)
		if not self.current_cost_center:
			frappe.throw(_("Set a Cost Center on crew {0} first.").format(get_link_to_form("Crew Formation", self.crew)))

		if getdate(self.from_date) > getdate(self.to_date):
			frappe.throw(_("Transfer From cannot be after Transfer To."))
		if self.target_cost_center == self.current_cost_center:
			frappe.throw(_("Target Cost Center is the crew's own cost center {0}.").format(frappe.bold(self.current_cost_center)))
		cc = frappe.db.get_value("Cost Center", self.target_cost_center, ["company", "is_group", "disabled"], as_dict=True)
		if not cc or cc.company != self.company or cc.is_group or cc.disabled:
			frappe.throw(
				_("Target Cost Center {0} must be an enabled, non-group cost center of {1}.").format(
					frappe.bold(self.target_cost_center), self.company
				)
			)

		if not self.employees and not self.fleet:
			self.set_crew_details()
		self.validate_no_overlap()

	def set_crew_details(self):
		details = get_crew_details(self.crew)
		self.set("employees", details["employees"])
		self.set("fleet", details["fleet"])

	def validate_no_overlap(self):
		"""Not available for other projects: no other submitted transfer of the crew, or of one of
		its employees / units (moved to another crew since), in the same period."""
		others = frappe.get_all(
			"Crew Transfer",
			filters={
				"docstatus": 1,
				"name": ("!=", self.name),
				"status": ("!=", CANCELLED),
				"from_date": ("<=", self.to_date),
				"to_date": (">=", self.from_date),
			},
			fields=["name", "crew", "crew_name", "target_cost_center", "from_date", "to_date"],
		)
		if not others:
			return

		def period(t):
			return _("{0} to {1}").format(formatdate(t.from_date), formatdate(t.to_date))

		for t in others:
			if t.crew == self.crew:
				frappe.throw(
					_("Crew {0} is already transferred to {1} from {2} by {3}.").format(
						frappe.bold(self.crew_name), t.target_cost_center, period(t), get_link_to_form("Crew Transfer", t.name)
					),
					title=_("Crew Not Available"),
				)

		by_name = {t.name: t for t in others}
		members = {
			(r.employee_type, r.employee): r.parent
			for r in frappe.get_all(
				"Crew Transfer Employee",
				filters={"parent": ("in", list(by_name)), "parenttype": "Crew Transfer"},
				fields=["employee_type", "employee", "parent"],
			)
		}
		for row in self.employees:
			t = by_name.get(members.get((row.employee_type, row.employee)))
			if t:
				frappe.throw(
					_("Row {0}: {1} is on transfer {2} with crew {3} from {4}.").format(
						row.idx, frappe.bold(row.employee_name or row.employee), get_link_to_form("Crew Transfer", t.name), t.crew_name, period(t)
					),
					title=_("Employee Not Available"),
				)
		units = {
			cstr(r.equipment_number).strip().upper(): r.parent
			for r in frappe.get_all(
				"Crew Transfer Fleet",
				filters={"parent": ("in", list(by_name)), "parenttype": "Crew Transfer"},
				fields=["equipment_number", "parent"],
			)
		}
		for row in self.fleet:
			t = by_name.get(units.get(cstr(row.equipment_number).strip().upper()))
			if t:
				frappe.throw(
					_("Fleet row {0}: {1} is on transfer {2} with crew {3} from {4}.").format(
						row.idx, frappe.bold(row.equipment_number), get_link_to_form("Crew Transfer", t.name), t.crew_name, period(t)
					),
					title=_("Equipment Not Available"),
				)

	def on_submit(self):
		self.db_set("status", SCHEDULED)
		update_transfer(self)

	def on_cancel(self):
		if self.status == IN_PROGRESS:
			move_crew(self, self.target_cost_center, self.current_cost_center)
		self.db_set("status", CANCELLED)


def get_in_progress_transfer(crew):
	return frappe.db.get_value(
		"Crew Transfer",
		{"crew": crew, "docstatus": 1, "status": IN_PROGRESS},
		["name", "current_cost_center", "target_cost_center", "from_date", "to_date"],
		as_dict=True,
	)


def get_home_cost_center(crew):
	"""The crew's own cost center: the one it returns to when a transfer is in progress."""
	transfer = get_in_progress_transfer(crew)
	if transfer:
		return transfer.current_cost_center
	return frappe.db.get_value("Crew Formation", crew, "cost_center")


@frappe.whitelist()
def get_crew_cost_center(crew, date=None):
	"""The crew's cost center on a date: a submitted transfer's target in its period, else its own."""
	date = getdate(date or today())
	target = frappe.db.get_value(
		"Crew Transfer",
		{"crew": crew, "docstatus": 1, "status": ("!=", CANCELLED), "from_date": ("<=", date), "to_date": (">=", date)},
		"target_cost_center",
	)
	return target or get_home_cost_center(crew)


@frappe.whitelist()
def get_crew_details(crew):
	"""Get Crew Details: the crew's own cost center, and its active employees and fleet."""
	frappe.has_permission("Crew Formation", "read", crew, throw=True)
	doc = frappe.get_doc("Crew Formation", crew)
	return {
		"current_cost_center": get_home_cost_center(crew),
		"employees": [
			{f: row.get(f) for f in ("employee_type", "employee", "employee_name", "designation", "department")}
			for row in doc.employees
			if row.is_active
		],
		"fleet": [
			{
				f: row.get(f)
				for f in ("equipment_type", "equipment_number", "equipment_name", "contract_type", "contract", "operator", "operator_name")
			}
			for row in doc.fleet
			if row.status == "Active"
		],
	}


def move_crew(transfer, from_cost_center, to_cost_center):
	if frappe.db.get_value("Crew Formation", transfer.crew, "cost_center") != from_cost_center:
		frappe.msgprint(
			_("Crew {0}'s cost center was changed, so it was left as it is.").format(transfer.crew_name), alert=True
		)
		return
	frappe.db.set_value("Crew Formation", transfer.crew, "cost_center", to_cost_center)
	frappe.get_doc("Crew Formation", transfer.crew).add_comment(
		"Info",
		_("Cost Center changed from {0} to {1} by Crew Transfer {2}").format(
			from_cost_center, to_cost_center, get_link_to_form("Crew Transfer", transfer.name)
		),
	)


def update_transfer(transfer, date=None):
	"""Move the crew as the transfer's period says on the date (today)."""
	date = getdate(date or today())
	if transfer.status == SCHEDULED and getdate(transfer.from_date) <= date:
		if getdate(transfer.to_date) < date:  # the whole period already passed
			transfer.db_set("status", COMPLETED)
			return
		move_crew(transfer, transfer.current_cost_center, transfer.target_cost_center)
		transfer.db_set("status", IN_PROGRESS)
	elif transfer.status == IN_PROGRESS and getdate(transfer.to_date) < date:
		move_crew(transfer, transfer.target_cost_center, transfer.current_cost_center)
		transfer.db_set("status", COMPLETED)


def update_crew_transfers():
	"""Daily: end the transfers whose period is over, then start the ones that begin today."""
	for status in (IN_PROGRESS, SCHEDULED):
		for name in frappe.get_all(
			"Crew Transfer", filters={"docstatus": 1, "status": status}, pluck="name", order_by="from_date asc"
		):
			try:
				update_transfer(frappe.get_doc("Crew Transfer", name))
				frappe.db.commit()
			except Exception:
				frappe.db.rollback()
				frappe.log_error(title=f"Crew Transfer {name}")
