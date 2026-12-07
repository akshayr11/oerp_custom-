// (() => {
//     frappe.ui.form.on('Blanket Order', {
//         refresh(frm) {
//             if (!frm.fields_dict.custom_is_superseded) return;
//             if (frm.doc.docstatus === 0) {
//                 frm.set_query('custom_vendor_contract',()=>({filters:{docstatus:1,custom_contract_status:['!=','Superseded'],custom_is_variation_contract:0,...(frm.doc.supplier ? {vendor:frm.doc.supplier} : {})}}));
//             }
//             if (frm.doc.docstatus !== 1) return;
//             if (frm.doc.custom_is_superseded) {
//                 frm.remove_custom_button(__('Purchase Order'),__('Create'));
//                 frm.remove_custom_button(__('Purchase Order'));
//                 frappe.after_ajax(()=>{frm.remove_custom_button(__('Purchase Order'),__('Create'));frm.remove_custom_button(__('Purchase Order'));});
//                 frm.set_intro(__('This Blanket Order is superseded. Its original POs remain valid, but it cannot be used for further purchasing.'),'orange');
//             }
//             [['Previous Blanket Order','Blanket Order',frm.doc.custom_previous_blanket_order],
//              ['Superseding Blanket Order','Blanket Order',frm.doc.custom_superseded_by],
//              ['Original Blanket Order','Blanket Order',frm.doc.custom_original_blanket_order],
//              ['Variation Material Request','Material Request',frm.doc.custom_variation_material_request]].forEach(([label,dt,name])=>{
//                 if(name)frm.add_custom_button(__(label),()=>frappe.set_route('Form',dt,name),__('View'));
//              });
//         }
//     });
// })();

(() => {

    frappe.ui.form.on("Blanket Order", {

        refresh(frm) {
            if (!frm.fields_dict.custom_is_superseded) return;

            if (frm.doc.docstatus === 0) {
                set_vendor_contract_query(frm);
            }

            if (frm.doc.docstatus !== 1) return;

            if (cint(frm.doc.custom_is_superseded)) {
                restrict_superseded_blanket_order(frm);
            }

            add_variation_navigation_buttons(frm);
        }

    });


    function set_vendor_contract_query(frm) {
        frm.set_query("custom_vendor_contract", () => ({
            filters: {
                docstatus: 1,
                custom_contract_status: ["!=", "Superseded"],
                custom_is_variation_contract: 0,
                ...(frm.doc.supplier
                    ? { vendor: frm.doc.supplier }
                    : {})
            }
        }));
    }


    function restrict_superseded_blanket_order(frm) {
        frm.disable_save();

        remove_purchase_order_buttons(frm);

        frappe.after_ajax(() => {
            if (
                frm.doc.docstatus === 1 &&
                cint(frm.doc.custom_is_superseded)
            ) {
                frm.disable_save();
                remove_purchase_order_buttons(frm);
            }
        });

        frm.set_intro(
            __(
                "This Blanket Order has been superseded. " +
                "Its existing Purchase Orders remain valid, " +
                "but it cannot be modified or used for further purchasing."
            ),
            "orange"
        );
    }


    function remove_purchase_order_buttons(frm) {
        frm.remove_custom_button(
            __("Purchase Order"),
            __("Create")
        );

        frm.remove_custom_button(
            __("Purchase Order")
        );
    }


    function add_variation_navigation_buttons(frm) {
        const links = [
            {
                label: "Previous Blanket Order",
                doctype: "Blanket Order",
                name: frm.doc.custom_previous_blanket_order
            },
            {
                label: "Superseding Blanket Order",
                doctype: "Blanket Order",
                name: frm.doc.custom_superseded_by
            },
            {
                label: "Original Blanket Order",
                doctype: "Blanket Order",
                name: frm.doc.custom_original_blanket_order
            },
            {
                label: "Variation Material Request",
                doctype: "Material Request",
                name: frm.doc.custom_variation_material_request
            }
        ];

        links.forEach(({ label, doctype, name }) => {
            if (!name || name === frm.doc.name) return;

            frm.add_custom_button(
                __(label),
                () => {
                    frappe.set_route("Form", doctype, name);
                },
                __("View")
            );
        });
    }

})();