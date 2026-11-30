// Closing Type "Yearly": From / To are the Fiscal Year's dates (read-only);
// Closing Account Head defaults to the company's Retained Earnings account.
frappe.ui.form.on("Period Closing Voucher", {
	onload(frm) {
		if (frm.is_new()) oerp_set_closing_defaults(frm);
	},
	company: (frm) => oerp_set_closing_defaults(frm, true),
	fiscal_year: (frm) => oerp_set_closing_defaults(frm),
	closing_type: (frm) => oerp_set_closing_defaults(frm),
});

function oerp_set_closing_defaults(frm, company_changed) {
	if (!frm.doc.company || frm.doc.docstatus) return;
	frappe.call({
		method: "oerp_custom.overrides.month_closing.get_closing_defaults",
		args: { company: frm.doc.company, fiscal_year: frm.doc.fiscal_year },
		callback(r) {
			const d = r.message || {};
			if (d.closing_account_head && (company_changed || !frm.doc.closing_account_head)) {
				frm.set_value("closing_account_head", d.closing_account_head);
			}
			if (frm.doc.closing_type === "Yearly" && d.period_start_date) {
				// after ERPNext's own fiscal_year handler (start date after the previous closing)
				setTimeout(() => {
					frm.set_value("period_start_date", d.period_start_date);
					frm.set_value("period_end_date", d.period_end_date);
				}, 300);
			}
		},
	});
}
