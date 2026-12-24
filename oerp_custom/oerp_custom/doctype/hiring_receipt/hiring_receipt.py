# Copyright (c) 2026, akshay and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt


class HiringReceipt(Document):
	def before_insert(self):
		# the naming series starts with the company's abbreviation (.ABBR.)
		from oerp_custom.overrides.hiring_receipt import get_company

		self.company = get_company(hiring_contract=self.hiring_contract, purchase_order=self.purchase_order)

	def validate(self):
		from oerp_custom.overrides.hiring_vehicle import validate_single_source

		validate_single_source(self)
		self.set_contract_details()
		self.validate_units()
		self.set_vat_rates()
		self.calculate_row_amounts()
		self.calculate_totals()
		self.validate_rejection_remarks()

	def set_contract_details(self):
		"""Company, vendor, payment term, contract dates and Contract Value (total value of the contract) --
		from the Hiring Contract, or for a Purchase Order from its Vendor Contract."""
		from oerp_custom.overrides.hiring_receipt import get_company, get_contract_details

		self.company = get_company(hiring_contract=self.hiring_contract, purchase_order=self.purchase_order)
		self.update(get_contract_details(purchase_order=self.purchase_order, hiring_contract=self.hiring_contract))

	def validate_units(self):
		"""A timesheet's unit (equipment + Vehicle Reg. No.) once on the receipt, and each
		row's own pairing must be a real row on that Equipment Timesheet -- the client only
		fetches/fills this nicely (hiring_receipt.js); this is what actually enforces it for
		API/import-created Hiring Receipts, same convention as
		oerp_custom.overrides.item.validate_item_category.
		"""
		from oerp_custom.overrides.hiring_receipt import get_timesheet_row
		from oerp_custom.overrides.hiring_vehicle import unit_key

		timesheets = {}
		seen = {}
		for row in self.get("timesheets") or []:
			key = (row.timesheet, *unit_key(row.equipment, row.get("vehicle_number")))
			if row.timesheet and row.equipment:
				if row.timesheet not in timesheets:
					timesheets[row.timesheet] = frappe.get_doc("Equipment Timesheet", row.timesheet)
				# a vehicle split between cost centers has a timesheet row (and receipt row) per cost center
				ts_row = get_timesheet_row(
					timesheets[row.timesheet], row.equipment, row.get("vehicle_number"), row.get("timesheet_detail")
				)
				row.timesheet_detail = ts_row.name
				row.cost_center = ts_row.cost_center
				key = (row.timesheet, ts_row.name)

			if key in seen:
				frappe.throw(
					_("Row {0}: {1} of timesheet {2} is already on row {3}.").format(
						row.idx, frappe.bold(row.equipment_description or row.equipment), row.timesheet, seen[key]
					)
				)
			seen[key] = row.idx

	def set_vat_rates(self):
		"""A Purchase Order receipt: each row's VAT % from its Vendor Contract item, so a draft
		fetched with the item's own VAT is corrected on save."""
		if not self.purchase_order or self.docstatus != 0:
			return
		from oerp_custom.overrides.hiring_receipt import get_row_vat_rate

		for row in self.get("timesheets") or []:
			if row.equipment:
				rate = get_row_vat_rate(self.purchase_order, row.equipment, row.get("vehicle_number"), self.company)
				if rate is not None:
					row.vat_rate = rate

	def calculate_row_amounts(self):
		"""Recomputed on every save, not just when a row is first added —
		Amount/OT Amount/Net Amount/VAT all depend on OT Rate, which the
		user fills in after the row's hours/rate are fetched, so this is
		what keeps them authoritative rather than trusting the client.
		"""
		from oerp_custom.overrides.hiring_receipt import get_row_operational_hours, monthly_hourly_rate

		cache = {}
		for row in self.get("timesheets") or []:
			if row.billing_frequency == "Monthly":
				if row.uom != "Month":
					# saved under the old hours-based Monthly model -- its Quantity is hours
					frappe.throw(
						_("Row {0}: {1} was fetched with the old Monthly calculation. Remove the row and use Get Items From > Timesheets again.").format(
							row.idx, frappe.bold(row.equipment_description or row.equipment)
						),
						title=_("Fetch Timesheets Again"),
					)
				# full monthly rate for the share of the month on hire; short hours come
				# off once below, as Breakdown Hours x Deduction Rate
				row.amount = flt(row.monthly_rate) * flt(row.quantity)
				# Hourly Rate = Monthly Rate / (contract's normal hours per day x days in month)
				row.rate = monthly_hourly_rate(
					row.monthly_rate, row.service_from, get_row_operational_hours(self, row, cache)
				)
			else:
				row.amount = flt(row.quantity) * flt(row.rate)

			row.ot_amount = flt(row.overtime_hours) * flt(row.ot_rate)
			if flt(row.deduction_rate):
				row.deduction_amount = flt(row.breakdown_hours) * flt(row.deduction_rate)
			row.net_amount = flt(row.amount) + flt(row.ot_amount) - flt(row.deduction_amount)
			row.vat_amount = flt(row.net_amount) * flt(row.vat_rate) / 100 if row.vat_rate else 0
			row.net_amount_incl_vat = flt(row.net_amount) + flt(row.vat_amount)

	def calculate_totals(self):
		total_amount = total_ot = total_deduction = total_vat = 0
		for row in self.get("timesheets") or []:
			total_amount += flt(row.amount)
			total_ot += flt(row.ot_amount)
			total_deduction += flt(row.deduction_amount)
			total_vat += flt(row.vat_amount)

		net_amount = total_amount + total_ot - total_deduction

		self.total_amount = total_amount
		self.total_ot_amount = total_ot
		self.total_deduction_amount = total_deduction
		self.net_amount = net_amount
		self.total_vat_amount = total_vat
		self.grand_total = net_amount + total_vat

	def validate_rejection_remarks(self):
		"""mandatory_depends_on on the field only enforces this in the
		browser — re-checked here so apply_workflow calls, the API and Data
		Import can't reject without a reason either.
		"""
		if self.workflow_state == "Rejected" and not (self.rejection_remarks or "").strip():
			frappe.throw(
				_("Rejection Remarks is mandatory when rejecting a Hiring Receipt."),
				frappe.MandatoryError,
			)

	def on_submit(self):
		"""Submitting only happens via the workflow's Approve transition, so
		this is "Transport approval of the Hiring Receipt followed by
		creation of Purchase Receipt" — in the same transaction, no separate
		button.
		"""
		from oerp_custom.overrides.hiring_receipt import create_purchase_receipt

		create_purchase_receipt(self.name)
