// Copyright (c) 2026, akshay and contributors
// For license information, please see license.txt

const DAY_FIELDS = Array.from({ length: 31 }, (_, i) => `day_${i + 1}`);

frappe.ui.form.on("Equipment Timesheet", {
	setup(frm) {
		// Only a live (submitted, not cancelled) contract/PO has real equipment
		// rows and a Total Operational Hours cap to compute against.
		frm.set_query("hiring_contract", () => {
			return { filters: { docstatus: 1 } };
		});
		frm.set_query("purchase_order", () => ({
			query: "oerp_custom.overrides.equipment_timesheet.hiring_purchase_order_query",
		}));
	},

	onload(frm) {
		if (frm.is_new()) set_company(frm);
	},

	refresh(frm) {
		set_day_columns(frm);
		if (frm.doc.hiring_contract && frm.is_new()) {
			frm.add_custom_button(__("Equipment from Contract"), () => get_equipment_from_contract(frm), __("Get"));
		}
		if (frm.doc.purchase_order && frm.is_new()) {
			frm.add_custom_button(__("Equipment from Purchase Order"), () => get_equipment_from_po(frm), __("Get"));
		}

		if (frm.doc.docstatus === 0) {
			frm.add_custom_button(__("Download Template"), () => download_template(frm), __("Monthly Sheet"));
			frm.add_custom_button(__("Upload Timesheet"), () => upload_timesheet(frm), __("Monthly Sheet"));
		}

		if ((frm.doc.details || []).length) {
			frm.add_custom_button(__("Apply Same Hours to All"), () => apply_same_hours_dialog(frm));
		}

		if (frm.doc.workflow_state === "Approved") {
			frm.add_custom_button(__("Hiring Receipt"), () => {
				frappe.model.open_mapped_doc({
					method: "oerp_custom.overrides.equipment_timesheet.create_hiring_receipt",
					frm: frm,
				});
			}, __("Create"));
		}
	},

	hiring_contract(frm) {
		frm._contract_threshold = undefined;
		frm._monthly_equipment_set = undefined;
		set_company(frm);
		frm.refresh();
		recalculate_all_rows(frm);
	},

	purchase_order(frm) {
		frm._po_units = undefined;
		set_company(frm);
		frm.refresh();
		recalculate_all_rows(frm);
	},

	// The Normal/OT/BD split depends on the period's own length (day_31 on
	// a 30-day period must not count as a real day — see
	// get_active_day_fields) — without these, changing the dates after
	// hours are already entered leaves every row's live preview stale
	// until something else happens to touch it.
	service_from_date(frm) {
		set_day_columns(frm);
		recalculate_all_rows(frm);
	},
	service_to_date(frm) {
		set_day_columns(frm);
		recalculate_all_rows(frm);
	},
});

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

// Day columns in the table: each headed by its date (day_1 = Service From), days past the
// period hidden. Without a period they keep their numbers 1-31.
function set_day_columns(frm) {
	const grid = frm.fields_dict.details && frm.fields_dict.details.grid;
	if (!grid || !grid.set_column_disp_in_list_view) return;
	const { service_from_date: from } = frm.doc;
	const active = new Set(get_active_day_fields(frm));
	DAY_FIELDS.forEach((fieldname, i) => {
		const df = frappe.meta.get_docfield("Equipment Timesheet Detail", fieldname, frm.doc.name);
		if (df) {
			df.label = from ? moment(frappe.datetime.add_days(from, i)).format("DD MMM") : String(i + 1);
		}
	});
	grid.set_column_disp_in_list_view(DAY_FIELDS.filter((f) => !active.has(f)), false);
	grid.set_column_disp_in_list_view([...active], true);
}

// equipment + Vehicle Reg. No. together identify a hired unit
function unit_key(equipment, vehicle_number) {
	return `${equipment || ""}::${(vehicle_number || "").trim().toUpperCase()}`;
}

function recalculate_all_rows(frm) {
	(frm.doc.details || []).forEach((row) => recalculate_row(frm, row.doctype, row.name));
}

const NOT_BILLABLE_STATUSES = new Set(["Idle", "Overtime", "Off", "De-hired"]);

frappe.ui.form.on("Equipment Timesheet Detail", {
	equipment(frm, cdt, cdn) {
		recalculate_row(frm, cdt, cdn);
	},
	vehicle_number(frm, cdt, cdn) {
		recalculate_row(frm, cdt, cdn);
	},
	status(frm, cdt, cdn) {
		recalculate_row(frm, cdt, cdn);
	},
	// a vehicle in two cost centers: one row each, with its own From / To Date
	from_date(frm, cdt, cdn) {
		recalculate_row(frm, cdt, cdn);
	},
	to_date(frm, cdt, cdn) {
		recalculate_row(frm, cdt, cdn);
	},
});

// One handler shared by all 31 day fields, wired below.
DAY_FIELDS.forEach((fieldname) => {
	frappe.ui.form.on("Equipment Timesheet Detail", fieldname, (frm, cdt, cdn) => {
		recalculate_row(frm, cdt, cdn);
	});
});

function get_equipment_from_contract(frm) {
	frappe.call({
		method: "frappe.client.get",
		args: { doctype: "Hiring Contract", name: frm.doc.hiring_contract },
		callback(r) {
			const contract = r.message;
			if (!contract || !contract.items || !contract.items.length) {
				frappe.msgprint(__("This contract has no equipment rows."));
				return;
			}

			frm.clear_table("details");
			contract.items.forEach((item) => {
				frm.add_child("details", {
					equipment: item.equipment,
					equipment_name: item.equipment_name,
					vehicle_number: item.vehicle_number,
					rate: item.rate,
				});
			});
			frm.refresh_field("details");
		},
	});
}

function get_equipment_from_po(frm) {
	get_po_units(frm).then((units) => {
		if (!units.length) {
			frappe.msgprint(__("No Vendor Contract-linked equipment rows were found on this Purchase Order."));
			return;
		}

		frm.clear_table("details");
		units.forEach((unit) => {
			frm.add_child("details", {
				equipment: unit.equipment,
				equipment_name: unit.equipment_name,
				vehicle_number: unit.vehicle_number,
				cost_center: unit.cost_center,
				rate: unit.rate,
			});
		});
		frm.refresh_field("details");
	});
}

// Resolved Vendor Contract units for this PO (equipment, vehicle_number, rate,
// frequency, total_operational_hours) -- backs both the "Get Equipment from
// Purchase Order" button and the live hours preview below.
function get_po_units(frm) {
	if (frm._po_units !== undefined) {
		return Promise.resolve(frm._po_units);
	}
	return frappe
		.call({
			method: "oerp_custom.overrides.equipment_timesheet.get_po_units",
			args: { purchase_order: frm.doc.purchase_order },
		})
		.then((r) => {
			frm._po_units = r.message || [];
			return frm._po_units;
		});
}

const UPLOAD_METHODS = "oerp_custom.oerp_custom.doctype.equipment_timesheet.equipment_timesheet";

function check_contract_and_period(frm) {
	if (!frm.doc.hiring_contract || !frm.doc.service_from_date || !frm.doc.service_to_date) {
		frappe.msgprint(__("Select the Contract, Service From and Service To first."));
		return false;
	}
	return true;
}

// Sheet with the contract's equipment and one column per day of the period.
function download_template(frm) {
	if (!check_contract_and_period(frm)) return;
	const args = new URLSearchParams({
		hiring_contract: frm.doc.hiring_contract,
		service_from_date: frm.doc.service_from_date,
		service_to_date: frm.doc.service_to_date,
	});
	window.open(`/api/method/${UPLOAD_METHODS}.download_template?${args}`);
}

// Filled sheet -> Details rows (replacing what is there) -> save, which
// works out the Normal / OT / BD hours on the server.
function upload_timesheet(frm) {
	if (!check_contract_and_period(frm)) return;

	const upload = () =>
		new frappe.ui.FileUploader({
			allow_multiple: false,
			make_attachments_public: false,
			restrictions: { allowed_file_types: [".xlsx", ".csv"] },
			...(frm.is_new() ? {} : { doctype: frm.doctype, docname: frm.doc.name, folder: "Home/Attachments" }),
			on_success(file) {
				frappe.call({
					method: `${UPLOAD_METHODS}.read_timesheet_file`,
					args: {
						file_url: file.file_url,
						hiring_contract: frm.doc.hiring_contract,
						service_from_date: frm.doc.service_from_date,
						service_to_date: frm.doc.service_to_date,
					},
					freeze: true,
					freeze_message: __("Reading timesheet..."),
					callback(r) {
						if (!r.message) return;
						frm.clear_table("details");
						r.message.forEach((row) => frm.add_child("details", row));
						frm.refresh_field("details");
						frm.save().then(() =>
							frappe.show_alert({
								message: __("{0} equipment rows uploaded", [r.message.length]),
								indicator: "green",
							})
						);
					},
				});
			},
		});

	if ((frm.doc.details || []).length) {
		frappe.confirm(__("The rows already entered will be replaced by the uploaded sheet. Continue?"), upload);
	} else {
		upload();
	}
}

function apply_same_hours_dialog(frm) {
	const d = new frappe.ui.Dialog({
		title: __("Apply Same Hours to All"),
		fields: [
			{
				fieldname: "hours",
				fieldtype: "Float",
				label: __("Hours per Day"),
				reqd: 1,
			},
			{
				fieldname: "from_day",
				fieldtype: "Int",
				label: __("From Day"),
				default: 1,
				reqd: 1,
			},
			{
				fieldname: "to_day",
				fieldtype: "Int",
				label: __("To Day"),
				default: 31,
				reqd: 1,
			},
		],
		primary_action_label: __("Apply"),
		primary_action(values) {
			const from_day = Math.max(1, cint(values.from_day));
			const to_day = Math.min(31, cint(values.to_day));

			(frm.doc.details || []).forEach((row) => {
				// only the row's own days (From / To Date)
				const own_days = new Set(get_row_day_fields(frm, row));
				for (let day = from_day; day <= to_day; day++) {
					if (own_days.has(`day_${day}`)) {
						frappe.model.set_value(row.doctype, row.name, `day_${day}`, values.hours);
					}
				}
			});
			d.hide();
		},
	});
	d.show();
}

function recalculate_row(frm, cdt, cdn) {
	const row = locals[cdt][cdn];

	// the row's own days: another row's days of a split vehicle are not breakdown here
	const active_day_fields = get_row_day_fields(frm, row);

	const apply = ({ threshold, is_monthly }) => {
		let day_total = 0;
		active_day_fields.forEach((f) => (day_total += flt(row[f])));

		if (NOT_BILLABLE_STATUSES.has(row.status)) {
			// Idle / Overtime / Off / De-hired: not ordinary running time,
			// so nothing here is billable regardless of hours entered.
			row.normal_hours = 0;
			row.overtime_hours = 0;
			row.breakdown_hours = 0;
		} else if (row.status === "Breakdown") {
			row.breakdown_hours = day_total;
			row.normal_hours = 0;
			row.overtime_hours = 0;
		} else if (threshold) {
			let normal = 0;
			let overtime = 0;
			let deficit = 0;
			active_day_fields.forEach((f) => {
				const value = flt(row[f]);
				normal += Math.min(value, threshold);
				overtime += Math.max(0, value - threshold);
				deficit += Math.max(0, threshold - value);
			});
			row.normal_hours = normal;
			row.overtime_hours = overtime;
			// Shortfall below the daily operational hours, for every billing
			// frequency (blank / Daily / Hourly too, not only Monthly).
			row.breakdown_hours = deficit;
		} else {
			row.normal_hours = day_total;
			row.overtime_hours = 0;
			row.breakdown_hours = 0;
		}

		frm.refresh_field("details");
		update_totals(frm);
	};

	get_unit_info(frm, row).then(apply);
}

// {threshold, is_monthly} for one row's own unit — a PO-sourced timesheet's rows can
// resolve to different Vendor Contracts, so this is per-row, not a single frm-wide value.
function get_unit_info(frm, row) {
	if (!frm.doc.purchase_order && !frm.doc.hiring_contract) {
		// nothing to look the daily hours up from yet: worked out once a PO / Contract is chosen
		return Promise.resolve({ threshold: 0, is_monthly: false });
	}
	if (frm.doc.purchase_order) {
		return get_po_units(frm).then((units) => {
			const unit =
				units.find((u) => u.equipment === row.equipment && (u.vehicle_number || "") === (row.vehicle_number || "")) ||
				units.find((u) => u.equipment === row.equipment);
			return {
				threshold: flt(unit && unit.total_operational_hours),
				is_monthly: !!(unit && unit.frequency === "Monthly"),
			};
		});
	}
	return Promise.all([get_contract_threshold(frm), get_monthly_equipment_set(frm)]).then(
		([threshold, monthly_equipment]) => ({
			threshold,
			is_monthly: monthly_equipment.has(unit_key(row.equipment, row.vehicle_number)),
		})
	);
}

function get_active_day_fields(frm) {
	// Bound to the timesheet's own period length — a 30-day period's
	// day_31 field isn't a real day, and must not be treated as "0 hours
	// logged, so a full threshold's worth of breakdown deficit."
	if (!(frm.doc.service_from_date && frm.doc.service_to_date)) {
		return DAY_FIELDS;
	}
	const from = frappe.datetime.str_to_obj(frm.doc.service_from_date);
	const to = frappe.datetime.str_to_obj(frm.doc.service_to_date);
	let period_days = Math.round((to - from) / (1000 * 60 * 60 * 24)) + 1;
	period_days = Math.max(1, Math.min(31, period_days));
	return DAY_FIELDS.slice(0, period_days);
}

// day_N fields of the row's own days: its From / To Date within the period (day_1 = Service From)
function get_row_day_fields(frm, row) {
	const fields = get_active_day_fields(frm);
	const { service_from_date: from, service_to_date: to } = frm.doc;
	if (!(from && to) || !(row.from_date || row.to_date)) {
		return fields;
	}
	const start = row.from_date && row.from_date > from ? row.from_date : from;
	const end = row.to_date && row.to_date < to ? row.to_date : to;
	const first = frappe.datetime.get_diff(start, from);
	const last = frappe.datetime.get_diff(end, from);
	return fields.slice(Math.max(first, 0), Math.max(last + 1, 0));
}

function get_contract_threshold(frm) {
	if (frm._contract_threshold !== undefined) {
		return Promise.resolve(frm._contract_threshold);
	}
	return frappe.db
		.get_value("Hiring Contract", frm.doc.hiring_contract, "total_operational_hours")
		.then((r) => {
			frm._contract_threshold = flt(r.message && r.message.total_operational_hours);
			return frm._contract_threshold;
		});
}

function get_monthly_equipment_set(frm) {
	if (frm._monthly_equipment_set !== undefined) {
		return Promise.resolve(frm._monthly_equipment_set);
	}
	return frappe
		.call({
			method: "frappe.client.get_list",
			args: {
				doctype: "Hiring Contract Item",
				filters: {
					parent: frm.doc.hiring_contract,
					parenttype: "Hiring Contract",
					frequency: "Monthly",
				},
				fields: ["equipment", "vehicle_number"],
				limit_page_length: 0,
			},
		})
		.then((r) => {
			frm._monthly_equipment_set = new Set((r.message || []).map((d) => unit_key(d.equipment, d.vehicle_number)));
			return frm._monthly_equipment_set;
		});
}

function update_totals(frm) {
	const totals = (frm.doc.details || []).reduce(
		(acc, row) => {
			acc.normal += flt(row.normal_hours);
			acc.ot += flt(row.overtime_hours);
			acc.bd += flt(row.breakdown_hours);
			return acc;
		},
		{ normal: 0, ot: 0, bd: 0 }
	);

	frm.set_value("total_normal_hours", totals.normal);
	frm.set_value("total_overtime_hours", totals.ot);
	frm.set_value("total_breakdown_hours", totals.bd);
}
