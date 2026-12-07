(() => {
    frappe.ui.form.on('Purchase Order', {
        refresh(frm) {
            if (!frm.fields_dict.items || !frm.fields_dict.items.grid.get_field('custom_vendor_contract')) return;
            frm.set_query('custom_vendor_contract','items',(doc,cdt,cdn)=>({
                query:'oerp_custom.doctype_functions.contract_variation_queries.vendor_contracts',
                filters:{vendor:frm.doc.supplier,item:locals[cdt][cdn].item_code}
            }));
        }
    });
})();
