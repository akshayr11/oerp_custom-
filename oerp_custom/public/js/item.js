// Item: "Item Group" is the item's Main Category (only group nodes, e.g.
// General Services, Sub Contracting); "Item Category" (fieldname
// item_sub_category) must be a child of that Item Group in the Item Group
// tree (e.g. Civil Project under Sub Contracting). This replaces the old
// separate Service Type doctype — Material Request's "By Service" filtering
// now matches on item_sub_category directly.
// oerp_custom.overrides.item.validate_item_category re-checks this on
// validate, so API/import-created Items follow the same rule.

frappe.ui.form.on("Item", {
	setup(frm) {
		frm.set_query("item_group", () => ({ filters: { is_group: 1 } }));
		set_sub_category_filter(frm);
	},

	item_group(frm) {
		set_sub_category_filter(frm);
		if (frm.doc.item_sub_category) {
			frm.set_value("item_sub_category", null);
		}
	},
});

function set_sub_category_filter(frm) {
	frm.set_query("item_sub_category", () => ({
		filters: { parent_item_group: frm.doc.item_group || "", is_group: 0 },
	}));
}
