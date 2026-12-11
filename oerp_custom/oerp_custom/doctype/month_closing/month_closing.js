// Copyright (c) 2026, akshay and contributors
// For license information, please see license.txt

const MONTHS = [
	"January", "February", "March", "April", "May", "June",
	"July", "August", "September", "October", "November", "December",
];

frappe.ui.form.on("Month Closing", {
	refresh(frm) {
		apply_lock(frm);
	},

	onload(frm) {
		frm.set_query("document_type", "closed_documents", () => ({
			query: "oerp_custom.overrides.month_closing.document_type_query",
		}));

		if (!frm.is_new()) return;

		if (!frm.doc.company) frm.set_value("company", frappe.defaults.get_user_default("Company"));
		if (!frm.doc.month || !frm.doc.year) {
			// default: the previous month
			const d = frappe.datetime.add_months(frappe.datetime.get_today(), -1);
			const date = frappe.datetime.str_to_obj(d);
			frm.set_value("month", MONTHS[date.getMonth()]);
			frm.set_value("year", date.getFullYear());
		}

		if (!(frm.doc.closed_documents || []).some((row) => row.document_type)) {
			frappe.call({
				method: "get_doctypes_for_closing",
				doc: frm.doc,
				callback(r) {
					if (r.message) {
						frm.clear_table("closed_documents");
						r.message.forEach((row) => {
							const c = frm.add_child("closed_documents");
							c.document_type = row.document_type;
							c.closed = row.closed;
						});
						frm.refresh_field("closed_documents");
					}
				},
			});
		}
	},

	month: (frm) => set_dates(frm),
	year: (frm) => set_dates(frm),
});

// A saved, Locked Month Closing: every field read-only; the Transaction Closing role may still
// uncheck Lock and edit Remarks (and save). Not frm.disable_form(): that also strips the form's write
// permission (frm.set_read_only), so Lock could never be unchecked even for that role.
// The server enforces the same (MonthClosing.validate_locked).
function apply_lock(frm) {
	if (!frm._lock_original_ro) {
		frm._lock_original_ro = {};
		frm.fields.forEach((f) => (frm._lock_original_ro[f.df.fieldname] = f.df.read_only || 0));
	}
	const locked = !frm.is_new() && !!frm.doc.locked;
	const can_unlock = frappe.user.has_role("Transaction Closing");

	Object.entries(frm._lock_original_ro).forEach(([fieldname, original]) => {
		let read_only = locked ? 1 : original;
		if (["locked", "remarks"].includes(fieldname) && locked && can_unlock) read_only = 0;
		frm.set_df_property(fieldname, "read_only", read_only);
	});

	if (locked && !can_unlock) {
		frm.disable_save();
		frm.set_intro(__("This month is locked. Only the Transaction Closing role can unlock it."), "orange");
	} else if (locked) {
		frm.set_intro(__("This month is locked. You can uncheck Lock and edit Remarks; everything else stays as it is."), "orange");
	} else {
		frm.set_intro("");
	}
}

function set_dates(frm) {
	const m = MONTHS.indexOf(frm.doc.month);
	if (m < 0 || !frm.doc.year) return;
	const start = frappe.datetime.obj_to_str(new Date(frm.doc.year, m, 1));
	frm.set_value("from_date", start);
	frm.set_value("to_date", frappe.datetime.add_days(frappe.datetime.add_months(start, 1), -1));
}
