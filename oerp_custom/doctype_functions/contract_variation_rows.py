import frappe
from frappe import _


def contract_rows(contract):
	result = {}
	for row in contract.vendor_contract_items_table:
		if not row.name or not row.item or row.name in result:
			frappe.throw(_("Invalid Vendor Contract item row {0}.").format(row.idx))
		result[row.name] = row
	return result


def resolve_contract_row(row, contract, ref_field="custom_vendor_contract_item"):
	"""Prefer the exact child reference; resolve legacy rows only if unambiguous."""
	candidates = [
		item for item in contract.vendor_contract_items_table
		if item.item == row.item_code
	]
	reference = row.get(ref_field)
	registration = row.get("custom_reg_no") or row.get("custom_contract_reg_no")
	if reference:
		candidates = [item for item in candidates if item.name == reference]
	elif registration:
		candidates = [item for item in candidates if item.get("reg_no") == registration]
	if len(candidates) != 1 or (
		registration and candidates[0].get("reg_no") != registration
	):
		frappe.throw(
			_("Cannot identify Vendor Contract {0} item for row {1} ({2}). Reconcile the source row reference.").format(
				contract.name, row.name, row.item_code
			)
		)
	return candidates[0]


def blanket_contract_rows(bo, contract):
	"""Map each contract child name to its Blanket Order child."""
	result = {}
	for row in bo.items:
		source = resolve_contract_row(row, contract)
		if source.name in result:
			frappe.throw(_("Multiple Blanket Order rows refer to contract item {0}.").format(source.name))
		result[source.name] = row
	return result


def variation_rows(mr, previous_rows):
	"""Existing items retain their exact predecessor; additions get independent keys."""
	result = {}
	for index, row in enumerate(mr.items):
		key = row.get("custom_previous_contract_item")
		if not row.item_code:
			frappe.throw(_("Item is required on variation row {0}.").format(row.idx))
		if key:
			previous = previous_rows.get(key)
			if not previous or previous.item != row.item_code or key in result:
				frappe.throw(_("Invalid or duplicate previous contract reference on variation row {0}.").format(row.idx))
		else:
			key = ("new", index)
		result[key] = row
	return result


def source_mr_row(row, mr):
	"""Never select an arbitrary duplicate Material Request row for accounting data."""
	matches = [item for item in mr.items if item.item_code == row.item]
	reference = row.get("custom_material_request_item")
	if reference:
		matches = [item for item in matches if item.name == reference]
		if len(matches) != 1:
			frappe.throw(_("Invalid Material Request source for contract row {0}.").format(row.name))
		return matches[0]
	if len(matches) == 1:
		return matches[0]
	if row.get("reg_no"):
		exact = [item for item in matches if item.get("custom_contract_reg_no") == row.reg_no]
		if len(exact) == 1:
			return exact[0]
	# A legacy original MR may not record registration numbers. The row
	# identity still comes from the contract, never from an MR item-code map.
	fields = ("warehouse", "cost_center", "expense_account", "project")
	if matches and all(
		len({item.get(field) or None for item in matches}) == 1 for field in fields
	):
		return matches[0]
	if matches:
		frappe.throw(_("Ambiguous accounting details for Vendor Contract row {0}. Link its source Material Request item.").format(row.name))
	return None


def approved_mr_rows(contract, mr, allow_legacy=False):
	"""Map approved MR child names to their generated contract children."""
	result = {}
	for row in contract.vendor_contract_items_table:
		ref = row.get("custom_material_request_item")
		matches = [item for item in mr.items if item.item_code == row.item]
		if ref:
			matches = [item for item in matches if item.name == ref]
		elif allow_legacy and len(matches) > 1:
			matches = [
				item for item in matches
				if (item.get("custom_contract_reg_no") or "") == (row.get("reg_no") or "")
			]
		elif not allow_legacy:
			matches = []
		if len(matches) != 1 or matches[0].name in result:
			frappe.throw(_("Invalid source references: cannot identify approved Variation MR item for contract row {0}.").format(row.idx))
		result[matches[0].name] = row
	if set(result) != {item.name for item in mr.items}:
		frappe.throw(_("Vendor Contract items must match the approved Variation MR."))
	return result


def contract_lineage(ctx, lock=False):
	"""Map every contract child to its original lineage across repeated revisions."""
	contracts = {
		name: frappe.get_doc("Vendor Contract", name, for_update=lock)
		for name in ctx.contracts
	}
	lineages = {}
	visiting = set()

	def visit(name):
		if name in lineages:
			return lineages[name]
		if name in visiting or name not in contracts:
			frappe.throw(_("Invalid Vendor Contract revision chain."))
		visiting.add(name)
		contract = contracts[name]
		rows = contract_rows(contract)
		if name == ctx.original:
			result = {key: key for key in rows}
		else:
			previous = contract.get("custom_previous_vendor_contract")
			prior = visit(previous)
			previous_rows = contract_rows(contracts[previous])
			mr = frappe.get_doc("Material Request", contract.custom_variation_material_request, for_update=lock)
			if mr.custom_previous_vendor_contract != previous or mr.docstatus != 1:
				frappe.throw(_("Invalid approved Variation MR for {0}.").format(name))
			mapped = approved_mr_rows(contract, mr, allow_legacy=True)
			mr_rows = {row.name: row for row in mr.items}
			result = {}
			for mr_row_name, row in mapped.items():
				approved = mr_rows[mr_row_name]
				ref = approved.get("custom_previous_contract_item")
				if ref and (ref not in prior or previous_rows[ref].item != row.item):
					frappe.throw(_("Invalid previous contract item for {0}.").format(row.name))
				result[row.name] = prior[ref] if ref else row.name
			if len(set(result.values())) != len(result):
				frappe.throw(_("Duplicate contract row lineage in {0}.").format(name))
		visiting.remove(name)
		lineages[name] = result
		return result

	for name in contracts:
		visit(name)
	return contracts, lineages
