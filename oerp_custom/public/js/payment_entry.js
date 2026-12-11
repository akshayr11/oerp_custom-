// Payment Entry: restrict the Reference Doc No (custom_reference_doc_no)
// link field to only show submitted Purchase Advance Requests.
// Series follows Payment Type (server: overrides/payment_entry.py, which is what
// actually applies it on insert -- this only shows it on the form).

// Keep in sync with PAYMENT_ENTRY_SERIES in overrides/payment_entry.py
const PE_SERIES = {
	Pay: "ACC-PAY-.YYYY.-.#####",
	Receive: "ACC-REC-.YYYY.-.#####",
};
const PE_DEFAULT_SERIES = "ACC-PAY-.YYYY.-.#####";

frappe.ui.form.on("Payment Entry", {
	setup(frm) {
		frm.set_query("custom_reference_doc_no", () => {
			return {
				filters: {
					docstatus: 1,
				},
			};
		});
	},

	refresh(frm) {
		if (frm.is_new()) {
			frm.set_df_property("naming_series", "read_only", 1);
			set_series_from_payment_type(frm);
		}
	},

	payment_type(frm) {
		set_series_from_payment_type(frm);
	},
});

function set_series_from_payment_type(frm) {
	if (!frm.is_new()) {
		return;
	}
	const series = PE_SERIES[frm.doc.payment_type] || PE_DEFAULT_SERIES;
	if (frm.doc.naming_series !== series) {
		frm.set_value("naming_series", series);
	}
}
