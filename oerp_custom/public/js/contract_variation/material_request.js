// (() => {
//     const api = 'oerp_custom.doctype_functions.contract_variation.';
//     const variationFields = [
//         'custom_previous_contract_qty', 'custom_cumulative_ordered_qty',
//         'custom_previous_contract_rate', 'custom_revised_contract_rate',
//         'custom_cumulative_ordered_value', 'custom_variation_qty',
//         'custom_outstanding_contract_qty', 'custom_revised_line_value',
//         'custom_variation_action', 'custom_contract_currency', 'custom_contract_item_tax_template'
//     ];
//
//     function setupVariationForm1(frm) {
//         if (!frm.doc.custom_is_contract_variation) return;
//         const draft = frm.doc.docstatus === 0;
//         const dateOnly = frm.doc.custom_variation_type === 'Date Variation';
//         const grid = frm.fields_dict.items.grid;
//         frm.set_df_property('items', 'read_only', !draft || dateOnly);
//         frm.set_df_property('custom_revised_start_date', 'read_only', !draft || frm.doc.custom_variation_type === 'Item Variation');
//         frm.set_df_property('custom_revised_end_date', 'read_only', !draft || frm.doc.custom_variation_type === 'Item Variation');
//         ['company', 'material_request_type', 'custom_by_material_', 'custom_by_service_', 'custom_by_hiring_', 'custom_by_assets_', 'custom_service_type'].forEach(f => {
//             if (frm.fields_dict[f]) frm.set_df_property(f, 'read_only', 1);
//         });
//         variationFields.forEach(f => grid.update_docfield_property(f, 'hidden', 0));
//         grid.update_docfield_property('custom_contract_reg_no', 'hidden', frm.doc.custom_by_hiring_ ? 0 : 1);
//         grid.update_docfield_property('custom_revised_contract_rate', 'read_only', !draft || dateOnly);
//         grid.update_docfield_property('custom_contract_item_tax_template', 'read_only', !draft || dateOnly);
//         grid.update_docfield_property('custom_contract_reg_no', 'read_only', !draft || dateOnly);
//         if (draft) frm.set_intro(__('Use Qty for the revised overall contract quantity and Revised Contract Rate for the approved supplier rate. The standard Rate is a buying-price-list field and is not used to apply this variation.'), 'blue');
//         else if (frm.doc.custom_variation_applied) frm.set_intro(__('Contract variation applied. Stock demand is intentionally stopped; the approval workflow remains completed.'), 'green');
//         frm.refresh_field('items');
//     }
//
//     function setupVariationForm(frm) {
//         const grid = frm.fields_dict.items.grid;
//
//         const is_variation = cint(
//             frm.doc.custom_is_contract_variation
//         ) === 1;
//
//         const draft = frm.doc.docstatus === 0;
//
//         const dateOnly =
//             frm.doc.custom_variation_type === "Date Variation";
//
//         grid.update_docfield_property(
//             "rate",
//             "hidden",
//             is_variation ? 1 : 0
//         );
//
//         grid.update_docfield_property(
//             "rate",
//             "read_only",
//             is_variation ? 1 : 0
//         );
//
//         grid.update_docfield_property(
//             "amount",
//             "hidden",
//             is_variation ? 1 : 0
//         );
//
//         grid.update_docfield_property(
//             "price_list_rate",
//             "hidden",
//             is_variation ? 1 : 0
//         );
//
//         grid.update_docfield_property(
//             "custom_revised_contract_rate",
//             "in_list_view",
//             is_variation ? 1 : 0
//         );
//
//         if (!is_variation) {
//             frm.refresh_field("items");
//             return;
//         }
//
//         frm.set_df_property(
//             "items",
//             "read_only",
//             !draft || dateOnly
//         );
//
//         frm.set_df_property(
//             "custom_revised_start_date",
//             "read_only",
//             !draft ||
//             frm.doc.custom_variation_type === "Item Variation"
//         );
//
//         frm.set_df_property(
//             "custom_revised_end_date",
//             "read_only",
//             !draft ||
//             frm.doc.custom_variation_type === "Item Variation"
//         );
//
//         [
//             "company",
//             "material_request_type",
//             "custom_by_material_",
//             "custom_by_service_",
//             "custom_by_hiring_",
//             "custom_by_assets_",
//             "custom_service_type"
//         ].forEach(fieldname => {
//             if (frm.fields_dict[fieldname]) {
//                 frm.set_df_property(
//                     fieldname,
//                     "read_only",
//                     1
//                 );
//             }
//         });
//
//         variationFields.forEach(fieldname => {
//             grid.update_docfield_property(
//                 fieldname,
//                 "hidden",
//                 0
//             );
//         });
//
//         grid.update_docfield_property(
//             "custom_contract_reg_no",
//             "hidden",
//             frm.doc.custom_by_hiring_ ? 0 : 1
//         );
//
//         [
//             "custom_revised_contract_rate",
//             "custom_contract_item_tax_template",
//             "custom_contract_reg_no"
//         ].forEach(fieldname => {
//             grid.update_docfield_property(
//                 fieldname,
//                 "read_only",
//                 !draft || dateOnly
//             );
//         });
//
//         if (draft) {
//             frm.set_intro(
//                 __(
//                     "Enter the revised total contract quantity in Qty " +
//                     "and the new supplier rate in Revised Contract Rate. " +
//                     "Previously ordered quantities retain their original rates."
//                 ),
//                 "blue"
//             );
//         } else if (frm.doc.custom_variation_applied) {
//             frm.set_intro(
//                 __("Contract variation applied successfully."),
//                 "green"
//             );
//         }
//
//         frm.refresh_field("items");
//     }
//
//     function removeNormalActions(frm) {
//         if (!frm.doc.custom_is_contract_variation) return;
//         ['Vendor Contract','Purchase Order','Request for Quotation','Supplier Quotation','Stock Entry','Work Order','Pick List'].forEach(label => {
//             frm.remove_custom_button(__(label), __('Create'));
//         });
//         ['Stop','Unstop','Reopen'].forEach(label => {
//             frm.remove_custom_button(__(label));
//             frm.remove_custom_button(__(label), __('Status'));
//         });
//     }
//
//     function calc(frm, cdt, cdn) {
//         if (!frm.doc.custom_is_contract_variation || frm.doc.docstatus !== 0) return;
//         const row = locals[cdt][cdn];
//         if (!row) return;
//         const qty = flt(row.qty), rate = flt(row.custom_revised_contract_rate);
//         const q = qty - flt(row.custom_previous_contract_qty);
//         const p = rate - flt(row.custom_previous_contract_rate);
//         const remaining = qty - flt(row.custom_cumulative_ordered_qty);
//         const action = !row.custom_previous_contract_item ? 'Additional Item' : q && p ? 'Quantity and Rate Variation' : q ? 'Quantity Variation' : p ? 'Rate Variation' : 'No Change';
//         frappe.model.set_value(cdt, cdn, {
//             custom_variation_qty: q,
//             custom_outstanding_contract_qty: remaining,
//             custom_revised_line_value: flt(row.custom_cumulative_ordered_value) + Math.max(remaining, 0) * rate,
//             custom_variation_action: action
//         });
//         if (remaining < 0) frappe.show_alert({message: __('Revised qty is below the committed qty.'), indicator: 'red'});
//         // Server refreshes the authoritative header totals on save and submission.
//     }
//
//     function dialog(frm, ctx) {
//         const d = new frappe.ui.Dialog({
//             title: __('Create Contract Variation'),
//             fields: [
//                 {fieldname:'contract_no', label:__('Contract Number'), fieldtype:'Data', read_only:1, default:ctx.contract_no},
//                 {fieldname:'active_contract', label:__('Active Vendor Contract'), fieldtype:'Link', options:'Vendor Contract', read_only:1, default:ctx.active_vendor_contract},
//                 {fieldname:'active_bo', label:__('Active Blanket Order'), fieldtype:'Link', options:'Blanket Order', read_only:1, default:ctx.active_blanket_order},
//                 {fieldname:'number', label:__('Variation Number'), fieldtype:'Int', read_only:1, default:ctx.next_variation_number},
//                 {fieldname:'sep', fieldtype:'Section Break'},
//                 {fieldname:'variation_type', label:__('Variation Type'), fieldtype:'Select', options:'Date Variation\nItem Variation\nDate and Item Variation', reqd:1},
//                 {fieldname:'revised_start_date', label:__('Revised Start Date'), fieldtype:'Date', default:ctx.contract_start_date, depends_on:"eval:doc.variation_type!='Item Variation'"},
//                 {fieldname:'revised_end_date', label:__('Revised End Date'), fieldtype:'Date', default:ctx.contract_end_date, depends_on:"eval:doc.variation_type!='Item Variation'"},
//                 {fieldname:'variation_reason', label:__('Variation Reason'), fieldtype:'Small Text', reqd:1}
//             ],
//             primary_action_label: __('Create Variation'),
//             primary_action(v) {
//                 frappe.call({method: api+'create_variation_material_request', args:{
//                     material_request:frm.doc.name, variation_type:v.variation_type,
//                     variation_reason:v.variation_reason,
//                     revised_start_date:v.variation_type==='Item Variation' ? ctx.contract_start_date : v.revised_start_date,
//                     revised_end_date:v.variation_type==='Item Variation' ? ctx.contract_end_date : v.revised_end_date
//                 }, freeze:true, freeze_message:__('Creating Contract Variation...'), callback(r){
//                     if (r.message) {d.hide(); frappe.set_route('Form','Material Request',r.message);}
//                 }});
//             }
//         });
//         d.show();
//     }
//
//     frappe.ui.form.on('Material Request', {
//         refresh(frm) {
//             setupVariationForm(frm);
//             removeNormalActions(frm);
//             if (frm.is_new() || frm.doc.docstatus !== 1) return;
//             const source = frm.doc.name;
//             frappe.call({method:api+'get_contract_variation_context', args:{material_request:source}, callback(r){
//                 if (frm.doc.name !== source || !r.message) return;
//                 const ctx=r.message;
//                 frm.add_custom_button(__('Create Contract Variation'),()=>dialog(frm,ctx),__('Create'));
//                 const links = [
//                     ['Active Vendor Contract','Vendor Contract',ctx.active_vendor_contract],
//                     ['Active Blanket Order','Blanket Order',ctx.active_blanket_order],
//                     ['Original Material Request','Material Request',ctx.original_material_request===source ? null : ctx.original_material_request],
//                     ['Previous Material Request','Material Request',frm.doc.custom_previous_material_request],
//                     ['Resulting Vendor Contract','Vendor Contract',frm.doc.custom_resulting_vendor_contract],
//                     ['Resulting Blanket Order','Blanket Order',frm.doc.custom_resulting_blanket_order]
//                 ];
//                 links.forEach(([label,dt,name])=>{if(name)frm.add_custom_button(__(label),()=>frappe.set_route('Form',dt,name),__('View'));});
//                 frm.add_custom_button(__('Contract Variations'),()=>frappe.set_route('List','Material Request',{custom_original_material_request:ctx.original_material_request}),__('View'));
//                 removeNormalActions(frm);
//             }});
//         },
//         custom_variation_type:setupVariationForm
//     });
//     frappe.ui.form.on('Material Request Item', {
//         items_add(frm,cdt,cdn) {
//             if (!frm.doc.custom_is_contract_variation) return;
//             frappe.model.set_value(cdt,cdn,'custom_contract_currency',frm.doc.custom_variation_currency);
//         },
//         qty:calc,
//         custom_revised_contract_rate:calc,
//         custom_contract_item_tax_template:calc
//     });
// })();


(() => {
    const api = 'oerp_custom.doctype_functions.contract_variation.';
    const variationFields = [
        'custom_previous_contract_qty', 'custom_cumulative_ordered_qty',
        'custom_previous_contract_rate', 'custom_revised_contract_rate',
        'custom_cumulative_ordered_value', 'custom_variation_qty',
        'custom_outstanding_contract_qty', 'custom_revised_line_value',
        'custom_variation_action', 'custom_contract_currency', 'custom_contract_item_tax_template'
    ];

    function setupVariationForm1(frm) {
        if (!frm.doc.custom_is_contract_variation) return;
        const draft = frm.doc.docstatus === 0;
        const dateOnly = frm.doc.custom_variation_type === 'Date Variation';
        const grid = frm.fields_dict.items.grid;
        frm.set_df_property('items', 'read_only', !draft || dateOnly);
        frm.set_df_property('custom_revised_start_date', 'read_only', !draft || frm.doc.custom_variation_type === 'Item Variation');
        frm.set_df_property('custom_revised_end_date', 'read_only', !draft || frm.doc.custom_variation_type === 'Item Variation');
        ['company', 'material_request_type', 'custom_by_material_', 'custom_by_service_', 'custom_by_hiring_', 'custom_by_assets_', 'custom_service_type'].forEach(f => {
            if (frm.fields_dict[f]) frm.set_df_property(f, 'read_only', 1);
        });
        variationFields.forEach(f => grid.update_docfield_property(f, 'hidden', 0));
        grid.update_docfield_property('custom_contract_reg_no', 'hidden', frm.doc.custom_by_hiring_ ? 0 : 1);
        grid.update_docfield_property('custom_revised_contract_rate', 'read_only', !draft || dateOnly);
        grid.update_docfield_property('custom_contract_item_tax_template', 'read_only', !draft || dateOnly);
        grid.update_docfield_property('custom_contract_reg_no', 'read_only', !draft || dateOnly);
        if (draft) frm.set_intro(__('Use Qty for the revised overall contract quantity and Revised Contract Rate for the approved supplier rate. The standard Rate is a buying-price-list field and is not used to apply this variation.'), 'blue');
        else if (frm.doc.custom_variation_applied) frm.set_intro(__('Contract variation applied. Stock demand is intentionally stopped; the approval workflow remains completed.'), 'green');
        frm.refresh_field('items');
    }

    function setupVariationForm(frm) {
        const grid = frm.fields_dict.items.grid;

        const is_variation = cint(
            frm.doc.custom_is_contract_variation
        ) === 1;

        const draft = frm.doc.docstatus === 0;

        const dateOnly =
            frm.doc.custom_variation_type === "Date Variation";

        grid.update_docfield_property(
            "rate",
            "hidden",
            is_variation ? 1 : 0
        );

        grid.update_docfield_property(
            "rate",
            "read_only",
            is_variation ? 1 : 0
        );

        grid.update_docfield_property(
            "amount",
            "hidden",
            is_variation ? 1 : 0
        );

        grid.update_docfield_property(
            "price_list_rate",
            "hidden",
            is_variation ? 1 : 0
        );

        grid.update_docfield_property(
            "custom_revised_contract_rate",
            "in_list_view",
            is_variation ? 1 : 0
        );

        if (!is_variation) {
            frm.refresh_field("items");
            return;
        }

        frm.set_df_property(
            "items",
            "read_only",
            !draft || dateOnly
        );

        frm.set_df_property(
            "custom_revised_start_date",
            "read_only",
            !draft ||
            frm.doc.custom_variation_type === "Item Variation"
        );

        frm.set_df_property(
            "custom_revised_end_date",
            "read_only",
            !draft ||
            frm.doc.custom_variation_type === "Item Variation"
        );

        [
            "company",
            "material_request_type",
            "custom_by_material_",
            "custom_by_service_",
            "custom_by_hiring_",
            "custom_by_assets_",
            "custom_service_type"
        ].forEach(fieldname => {
            if (frm.fields_dict[fieldname]) {
                frm.set_df_property(
                    fieldname,
                    "read_only",
                    1
                );
            }
        });

        variationFields.forEach(fieldname => {
            grid.update_docfield_property(
                fieldname,
                "hidden",
                0
            );
        });

        grid.update_docfield_property(
            "custom_contract_reg_no",
            "hidden",
            frm.doc.custom_by_hiring_ ? 0 : 1
        );

        [
            "custom_revised_contract_rate",
            "custom_contract_item_tax_template",
            "custom_contract_reg_no"
        ].forEach(fieldname => {
            grid.update_docfield_property(
                fieldname,
                "read_only",
                !draft || dateOnly
            );
        });

        if (draft) {
            frm.set_intro(
                __(
                    "Enter the revised total contract quantity in Qty " +
                    "and the new supplier rate in Revised Contract Rate. " +
                    "Previously ordered quantities retain their original rates."
                ),
                "blue"
            );
        } else if (frm.doc.custom_variation_applied) {
            frm.set_intro(
                __("Contract variation applied successfully."),
                "green"
            );
        }

        frm.refresh_field("items");
    }

    function removeNormalActions(frm) {
        if (!frm.doc.custom_is_contract_variation) return;
        ['Vendor Contract','Purchase Order','Request for Quotation','Supplier Quotation','Stock Entry','Work Order','Pick List'].forEach(label => {
            frm.remove_custom_button(__(label), __('Create'));
        });
        ['Stop','Unstop','Reopen'].forEach(label => {
            frm.remove_custom_button(__(label));
            frm.remove_custom_button(__(label), __('Status'));
        });
    }

    function calc(frm, cdt, cdn) {
        if (!frm.doc.custom_is_contract_variation || frm.doc.docstatus !== 0) return;
        const row = locals[cdt][cdn];
        if (!row) return;
        const qty = flt(row.qty), rate = flt(row.custom_revised_contract_rate);
        const q = qty - flt(row.custom_previous_contract_qty);
        const p = rate - flt(row.custom_previous_contract_rate);
        const remaining = qty - flt(row.custom_cumulative_ordered_qty);
        const action = !row.custom_previous_contract_item ? 'Additional Item' : q && p ? 'Quantity and Rate Variation' : q ? 'Quantity Variation' : p ? 'Rate Variation' : 'No Change';
        frappe.model.set_value(cdt, cdn, {
            custom_variation_qty: q,
            custom_outstanding_contract_qty: remaining,
            custom_revised_line_value: flt(row.custom_cumulative_ordered_value) + Math.max(remaining, 0) * rate,
            custom_variation_action: action
        });
        if (remaining < 0) frappe.show_alert({message: __('Revised qty is below the committed qty.'), indicator: 'red'});
        // Server refreshes the authoritative header totals on save and submission.
    }

    function dialog(frm, ctx) {
        const d = new frappe.ui.Dialog({
            title: __('Create Contract Variation'),
            fields: [
                {fieldname:'contract_no', label:__('Contract Number'), fieldtype:'Data', read_only:1, default:ctx.contract_no},
                {fieldname:'active_contract', label:__('Active Vendor Contract'), fieldtype:'Link', options:'Vendor Contract', read_only:1, default:ctx.active_vendor_contract},
                {fieldname:'active_bo', label:__('Active Blanket Order'), fieldtype:'Link', options:'Blanket Order', read_only:1, default:ctx.active_blanket_order},
                {fieldname:'number', label:__('Variation Number'), fieldtype:'Int', read_only:1, default:ctx.next_variation_number},
                {fieldname:'sep', fieldtype:'Section Break'},
                {fieldname:'variation_type', label:__('Variation Type'), fieldtype:'Select', options:'Date Variation\nItem Variation\nDate and Item Variation', reqd:1},
                {fieldname:'revised_start_date', label:__('Revised Start Date'), fieldtype:'Date', default:ctx.contract_start_date, depends_on:"eval:doc.variation_type!='Item Variation'"},
                {fieldname:'revised_end_date', label:__('Revised End Date'), fieldtype:'Date', default:ctx.contract_end_date, depends_on:"eval:doc.variation_type!='Item Variation'"},
                {fieldname:'variation_reason', label:__('Variation Reason'), fieldtype:'Small Text', reqd:1}
            ],
            primary_action_label: __('Create Variation'),
            primary_action(v) {
                frappe.call({method: api+'create_variation_material_request', args:{
                    material_request:frm.doc.name, original_vendor_contract:ctx.original_vendor_contract, variation_type:v.variation_type,
                    variation_reason:v.variation_reason,
                    revised_start_date:v.variation_type==='Item Variation' ? ctx.contract_start_date : v.revised_start_date,
                    revised_end_date:v.variation_type==='Item Variation' ? ctx.contract_end_date : v.revised_end_date
                }, freeze:true, freeze_message:__('Creating Contract Variation...'), callback(r){
                    if (r.message) {d.hide(); frappe.set_route('Form','Material Request',r.message);}
                }});
            }
        });
        d.show();
    }

    frappe.ui.form.on('Material Request', {
        refresh(frm) {
            setupVariationForm(frm);
            removeNormalActions(frm);
            if (frm.is_new() || frm.doc.docstatus !== 1) return;
            const source = frm.doc.name;
            frappe.call({method:api+'get_contract_variation_context', args:{material_request:source}, callback(r){
                if (frm.doc.name !== source || !r.message) return;
                const ctx=r.message;
                if (ctx.contracts) {
                    frm.add_custom_button(__('Create Contract Variation'), () => {
                        const choices = ctx.contracts.map((c, i) => ({
                            value: String(i),
                            label: [c.vendor, c.contract_no, c.active_vendor_contract].join(' | ')
                        }));
                        const select = new frappe.ui.Dialog({
                            title: __('Select Vendor Contract to Vary'),
                            fields: [{fieldname: 'contract', label: __('Active Vendor Contract'),
                                fieldtype: 'Select', options: choices, default: '0', reqd: 1}],
                            primary_action_label: __('Continue'),
                            primary_action(values) {
                                const selected = ctx.contracts[Number(values.contract)];
                                if (!selected) return;
                                select.hide();
                                dialog(frm, selected);
                            }
                        });
                        select.show();
                    }, __('Create'));
                    return;
                }
                frm.add_custom_button(__('Create Contract Variation'),()=>dialog(frm,ctx),__('Create'));
                const links = [
                    ['Active Vendor Contract','Vendor Contract',ctx.active_vendor_contract],
                    ['Active Blanket Order','Blanket Order',ctx.active_blanket_order],
                    ['Original Material Request','Material Request',ctx.original_material_request===source ? null : ctx.original_material_request],
                    ['Previous Material Request','Material Request',frm.doc.custom_previous_material_request],
                    ['Resulting Vendor Contract','Vendor Contract',frm.doc.custom_resulting_vendor_contract],
                    ['Resulting Blanket Order','Blanket Order',frm.doc.custom_resulting_blanket_order]
                ];
                links.forEach(([label,dt,name])=>{if(name)frm.add_custom_button(__(label),()=>frappe.set_route('Form',dt,name),__('View'));});
                frm.add_custom_button(__('Contract Variations'),()=>frappe.set_route('List','Material Request',{custom_original_material_request:ctx.original_material_request}),__('View'));
                removeNormalActions(frm);
            }});
        },
        custom_variation_type:setupVariationForm
    });
    frappe.ui.form.on('Material Request Item', {
        items_add(frm,cdt,cdn) {
            if (!frm.doc.custom_is_contract_variation) return;
            frappe.model.set_value(cdt,cdn,'custom_contract_currency',frm.doc.custom_variation_currency);
        },
        qty:calc,
        custom_revised_contract_rate:calc,
        custom_contract_item_tax_template:calc
    });
})();
