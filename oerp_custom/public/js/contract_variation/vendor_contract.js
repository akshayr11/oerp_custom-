(() => {
    frappe.ui.form.on('Vendor Contract', {
        refresh(frm) {
            if (!frm.fields_dict.custom_is_variation_contract) return;
            if (frm.doc.docstatus === 0 && !frm.doc.custom_is_variation_contract) {
                frm.set_query('material_request',()=>({filters:{docstatus:1,custom_is_contract_variation:0}}));
            }
            if (frm.doc.docstatus !== 1) return;
            const locked = frm.doc.custom_contract_status === 'Superseded' || frm.doc.custom_is_variation_contract;
            if (locked) {
                frm.remove_custom_button(__('Blanket Order'),__('Create'));
                frm.make_methods = {...(frm.make_methods || {}), 'Blanket Order':()=>frappe.throw(__('Blanket Orders are managed by Contract Variation.'))};
                // Original script checks asynchronously for missing Blanket Orders.
                frappe.after_ajax(()=>frm.remove_custom_button(__('Blanket Order'),__('Create')));
                frm.set_intro(frm.doc.custom_contract_status==='Superseded' ? __('This Vendor Contract has been superseded.') : __('Variation Vendor Contract No. {0}',[frm.doc.custom_variation_number]),'blue');
            }
            [['Original Vendor Contract','Vendor Contract',frm.doc.custom_original_vendor_contract],
             ['Previous Vendor Contract','Vendor Contract',frm.doc.custom_previous_vendor_contract],
             ['Superseding Vendor Contract','Vendor Contract',frm.doc.custom_superseded_by],
             ['Variation Material Request','Material Request',frm.doc.custom_variation_material_request]].forEach(([label,dt,name])=>{
                if(name) frm.add_custom_button(__(label),()=>frappe.set_route('Form',dt,name),__('View'));
             });
        }
    });
})();
