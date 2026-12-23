// Copyright (c) 2026, akshay and contributors
// For license information, please see license.txt

frappe.ui.form.on("Hiring Receipt", {
	setup(frm) {
		// Only a live (submitted, not cancelled) contract/PO has timesheets
		// worth pulling in.
		frm.set_query("hiring_contract", () => {
			return { filters: { docstatus: 1 } };
		});
		frm.set_query("purchase_order", () => {
			return { filters: { docstatus: 1 } };
		});

		frm.set_query("timesheet", "timesheets", () => {
			return {
				query: "oerp_custom.overrides.hiring_receipt.timesheet_query",
				filters: {
					hiring_contract: frm.doc.hiring_contract,
					purchase_order: frm.doc.purchase_order,
					service_month: frm.doc.service_month,
					service_year: frm.doc.service_year,
				},
			};
		});

		frm.set_query("equipment", "timesheets", (doc, cdt, cdn) => {
			const row = locals[cdt][cdn];
			return {
				query: "oerp_custom.overrides.hiring_receipt.equipment_in_timesheet_query",
				filters: { timesheet: row.timesheet },
			};
		});
	},

	onload(frm) {
		if (frm.is_new()) set_company(frm);
	},

	purchase_order(frm) {
		set_company(frm);
		set_contract_details(frm);
	},

	hiring_contract(frm) {
		set_company(frm);
		set_contract_details(frm);
	},

	refresh(frm) {
		if ((frm.doc.hiring_contract || frm.doc.purchase_order) && frm.doc.service_month && frm.doc.service_year) {
			frm.add_custom_button(__("Timesheets"), () => get_timesheets(frm), __("Get Items From"));
		}
	},
});

// a receipt row is for one timesheet row (a vehicle split between cost centers has one per cost center)
function row_key(row) {
	return row.timesheet_detail ? `${row.timesheet}::${row.timesheet_detail}` : unit_row_key(row);
}

// rows saved before the timesheet row was kept
function unit_row_key(row) {
	return `${row.timesheet}::${row.equipment}::${(row.vehicle_number || "").toUpperCase()}`;
}

function get_timesheets(frm) {
	frappe.call({
		method: "oerp_custom.overrides.hiring_receipt.get_timesheets_for_period",
		args: {
			hiring_contract: frm.doc.hiring_contract,
			purchase_order: frm.doc.purchase_order,
			service_month: frm.doc.service_month,
			service_year: frm.doc.service_year,
		},
		callback(r) {
			const rows = r.message || [];
			if (!rows.length) {
				frappe.msgprint(__("No Approved timesheets found for this contract and service month/year."));
				return;
			}

			const existing = new Set(
				(frm.doc.timesheets || []).map((row) => row_key(row))
			);
			let added = 0;
			rows.forEach((data) => {
				if (existing.has(row_key(data)) || existing.has(unit_row_key(data))) {
					return;
				}
				// all values come worked out from the server: set as they are, without the
				// equipment / vehicle triggers fetching the row again
				frm.add_child("timesheets", data);
				added += 1;
			});

			frm.refresh_field("timesheets");
			update_totals(frm);
			frappe.show_alert({
				message: __("{0} row(s) added, {1} already present.", [added, rows.length - added]),
				indicator: "green",
			});
		},
	});
}

frappe.ui.form.on("Hiring Receipt Timesheet", {
	timesheet(frm, cdt, cdn) {
		// A new timesheet invalidates whatever equipment was picked before.
		frappe.model.set_value(cdt, cdn, "equipment", null);
	},

	equipment(frm, cdt, cdn) {
		// another equipment: its own vehicle (filled in when the timesheet has it once)
		locals[cdt][cdn].vehicle_number = "";
		locals[cdt][cdn].timesheet_detail = "";
		fetch_row_details(frm, cdt, cdn);
	},

	vehicle_number(frm, cdt, cdn) {
		locals[cdt][cdn].timesheet_detail = "";
		fetch_row_details(frm, cdt, cdn);
	},

	ot_rate(frm, cdt, cdn) {
		recalculate_row_amount(frm, cdt, cdn);
	},

	deduction_rate(frm, cdt, cdn) {
		recalculate_row_amount(frm, cdt, cdn);
	},

	deduction_amount(frm, cdt, cdn) {
		recalculate_row_amount(frm, cdt, cdn);
	},
});

// The row of a timesheet unit: equipment + Vehicle Reg. No.
function fetch_row_details(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (!row.timesheet || !row.equipment || !(frm.doc.hiring_contract || frm.doc.purchase_order)) {
			return;
		}

		frappe.call({
			method: "oerp_custom.overrides.hiring_receipt.get_row_details",
			args: {
				hiring_contract: frm.doc.hiring_contract,
				purchase_order: frm.doc.purchase_order,
				timesheet: row.timesheet,
				equipment: row.equipment,
				vehicle_number: row.vehicle_number || null,
				timesheet_detail: row.timesheet_detail || null,
			},
			callback(r) {
				const data = r.message;
				if (!data) {
					return;
				}
				const current = locals[cdt][cdn];
				if (!current || current.timesheet !== row.timesheet || current.equipment !== row.equipment) {
					// row moved on while the call was in flight
					return;
				}
				Object.entries(data).forEach(([fieldname, value]) => {
					frappe.model.set_value(cdt, cdn, fieldname, value);
				});
				update_totals(frm);
			},
		});
}

// Mirrors the server's HiringReceipt.calculate_row_amounts() — a live
// preview only, since validate() recomputes authoritatively on save.
function recalculate_row_amount(frm, cdt, cdn) {
	const row = locals[cdt][cdn];
	row.ot_amount = flt(row.overtime_hours) * flt(row.ot_rate);
	if (flt(row.deduction_rate)) {
		row.deduction_amount = flt(row.breakdown_hours) * flt(row.deduction_rate);
	}
	row.net_amount = flt(row.amount) + flt(row.ot_amount) - flt(row.deduction_amount);
	row.vat_amount = row.vat_rate ? (flt(row.net_amount) * flt(row.vat_rate)) / 100 : 0;
	row.net_amount_incl_vat = flt(row.net_amount) + flt(row.vat_amount);
	frm.refresh_field("timesheets");
	update_totals(frm);
}

// Mirrors the server's HiringReceipt.calculate_totals().
function update_totals(frm) {
	const totals = (frm.doc.timesheets || []).reduce(
		(acc, row) => {
			acc.amount += flt(row.amount);
			acc.ot += flt(row.ot_amount);
			acc.deduction += flt(row.deduction_amount);
			acc.vat += flt(row.vat_amount);
			return acc;
		},
		{ amount: 0, ot: 0, deduction: 0, vat: 0 }
	);
	const net_amount = totals.amount + totals.ot - totals.deduction;

	frm.set_value("total_amount", totals.amount);
	frm.set_value("total_ot_amount", totals.ot);
	frm.set_value("total_deduction_amount", totals.deduction);
	frm.set_value("net_amount", net_amount);
	frm.set_value("total_vat_amount", totals.vat);
	frm.set_value("grand_total", net_amount + totals.vat);
}

// Company of the Purchase Order / Contract (set again on save). A new form otherwise starts with
// the user's default company, which may not be the contract's.
function set_company(frm) {
	const { hiring_contract, purchase_order } = frm.doc;
	if (!hiring_contract && !purchase_order) {
		frm.set_value("company", null);
		return;
	}
	frappe
		.xcall("oerp_custom.overrides.hiring_receipt.get_company", { hiring_contract, purchase_order })
		.then((company) => {
			// changed again while the call was in flight
			if (frm.doc.hiring_contract !== hiring_contract || frm.doc.purchase_order !== purchase_order) return;
			frm.set_value("company", company || null);
		});
}

// Vendor, payment term, dates and Contract Value: from the Hiring Contract, or for a Purchase
// Order from its Vendor Contract (re-set on save by HiringReceipt.set_contract_details).
function set_contract_details(frm) {
	if (!frm.doc.purchase_order && !frm.doc.hiring_contract) return;
	frappe.call({
		method: "oerp_custom.overrides.hiring_receipt.get_contract_details",
		args: { purchase_order: frm.doc.purchase_order, hiring_contract: frm.doc.hiring_contract },
		callback(r) {
			Object.entries(r.message || {}).forEach(([fieldname, value]) => frm.set_value(fieldname, value));
		},
	});
}
