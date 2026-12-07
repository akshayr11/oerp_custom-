frappe.ui.form.on("Asset Movement", {
	refresh(frm) {
		set_asset_query(frm);
		if (frm.doc.custom_is_hired_asset && frm.doc.custom_hiring_contract && frm.doc.docstatus === 0) {
			frm.add_custom_button(__("Fetch Hired Assets"), () => fetch_hired_assets(frm));
		}
	},
	custom_is_hired_asset(frm) {
		if (!frm.doc.custom_is_hired_asset) {
			frm.set_value("custom_hiring_contract", "");
		}
		set_asset_query(frm);
	},
	custom_hiring_contract(frm) {
		set_asset_query(frm);
	},
});

function set_asset_query(frm) {
	if (frm.doc.custom_is_hired_asset && frm.doc.custom_hiring_contract) {
		frm.set_query("asset", "assets", () => ({
			filters: { custom_hiring_contract: frm.doc.custom_hiring_contract },
		}));
	} else {
		frm.set_query("asset", "assets", () => ({}));
	}
}

function fetch_hired_assets(frm) {
	frappe.call({
		method: "frappe.client.get_list",
		args: {
			doctype: "Asset",
			filters: { custom_hiring_contract: frm.doc.custom_hiring_contract, docstatus: 1 },
			fields: ["name"],
			limit_page_length: 0,
		},
		callback: (r) => {
			const assets = (r.message || []).map((a) => a.name);
			if (!assets.length) {
				frappe.msgprint(__("No Assets found for this Hiring Contract."));
				return;
			}
			frm.clear_table("assets");
			assets.forEach((asset) => {
				frm.add_child("assets", { asset });
			});
			frm.refresh_field("assets");
		},
	});
}
