"""Blanket Order balance on Purchase Orders: early warning and a hard block.

For each Blanket Order item a PO orders (any PO line with a Blanket Order), "used" is what
submitted POs already ordered plus this PO, by quantity and by value (net amount):

    used > Blanket Order qty / value (+ Buying Settings > Blanket Order Allowance %)
        -> blocked: "only <balance> left"
    used >= Buying Settings > Blanket Order Warning % (default 80)
        -> warning on save; on submit the Blanket Order's owner gets a notification when this PO
           takes the item past that %

Core's own check (validate_against_blanket_order) only covers quantity, and only for lines with
Against Blanket Order ticked; this covers every line linked to a Blanket Order, value too.
"""

import frappe
from frappe import _
from frappe.utils import flt, fmt_money

WARNING_FIELD = "custom_blanket_order_warning_percent"
DEFAULT_WARNING = 80


def warning_percent():
	value = frappe.db.get_single_value("Buying Settings", WARNING_FIELD) if frappe.get_meta("Buying Settings").has_field(WARNING_FIELD) else None
	return flt(value) if value is not None and flt(value) > 0 else DEFAULT_WARNING


def get_usage(doc):
	"""(blanket_order, item_code) -> usage of this PO's Blanket Order items, this PO included."""
	this = {}
	for row in doc.get("items") or []:
		if row.get("blanket_order") and row.get("item_code"):
			u = this.setdefault((row.blanket_order, row.item_code), frappe._dict(qty=0, amount=0))
			u.qty += flt(row.qty)
			u.amount += flt(row.net_amount) or flt(row.amount)
	if not this:
		return {}

	blanket_orders = list({bo for bo, _item in this})
	limits = frappe.db.sql(
		"""select parent, item_code, sum(qty) as qty, sum(qty * rate) as amount
		from `tabBlanket Order Item` where parent in %(bos)s and parenttype = 'Blanket Order'
		group by parent, item_code""",
		{"bos": blanket_orders},
		as_dict=True,
	)
	ordered = frappe.db.sql(
		"""select poi.blanket_order, poi.item_code, sum(poi.qty) as qty, sum(poi.net_amount) as amount
		from `tabPurchase Order Item` poi join `tabPurchase Order` po on po.name = poi.parent
		where po.docstatus = 1 and po.name != %(name)s and poi.blanket_order in %(bos)s
		group by poi.blanket_order, poi.item_code""",
		{"bos": blanket_orders, "name": doc.name or ""},
		as_dict=True,
	)
	limit_by = {(r.parent, r.item_code): r for r in limits}
	ordered_by = {(r.blanket_order, r.item_code): r for r in ordered}
	company_of = {bo: frappe.db.get_value("Blanket Order", bo, "company") for bo in blanket_orders}

	usage = {}
	for key, mine in this.items():
		limit = limit_by.get(key)
		if not limit:
			continue  # item not on the Blanket Order: core / other checks handle that
		before = ordered_by.get(key) or frappe._dict(qty=0, amount=0)
		usage[key] = frappe._dict(
			blanket_order=key[0],
			item_code=key[1],
			limit_qty=flt(limit.qty),
			limit_amount=flt(limit.amount),
			before_qty=flt(before.qty),
			before_amount=flt(before.amount),
			used_qty=flt(before.qty) + mine.qty,
			used_amount=flt(before.amount) + mine.amount,
			company=company_of[key[0]],
		)
	return usage


def percent_used(u, before=False):
	"""The higher of qty % and value % used."""
	qty = u.before_qty if before else u.used_qty
	amount = u.before_amount if before else u.used_amount
	shares = []
	if u.limit_qty > 0:
		shares.append(qty / u.limit_qty * 100)
	if u.limit_amount > 0:
		shares.append(amount / u.limit_amount * 100)
	return max(shares) if shares else 0


def _money(value, company):
	return fmt_money(value, currency=frappe.get_cached_value("Company", company, "default_currency") if company else None)


def validate_blanket_order_balance(doc, method=None):
	"""PO validate: block above the Blanket Order balance, warn from the warning %."""
	if doc.docstatus == 2:
		return
	usage = get_usage(doc)
	if not usage:
		return

	allowance = flt(frappe.db.get_single_value("Buying Settings", "blanket_order_allowance"))
	over, near = [], []
	for u in usage.values():
		max_qty = u.limit_qty * (1 + allowance / 100)
		max_amount = u.limit_amount * (1 + allowance / 100)
		label = _("{0} on Blanket Order {1}").format(frappe.bold(u.item_code), frappe.bold(u.blanket_order))
		if u.limit_qty > 0 and u.used_qty > max_qty + 1e-6:
			over.append(
				_("{0}: ordering {1} more, only {2} left (Blanket Order qty {3}, already ordered {4}).").format(
					label, flt(u.used_qty - u.before_qty, 3), flt(max(max_qty - u.before_qty, 0), 3), flt(u.limit_qty, 3), flt(u.before_qty, 3)
				)
			)
		elif u.limit_amount > 0 and u.used_amount > max_amount + 0.01:
			over.append(
				_("{0}: ordering {1} more, only {2} left (Blanket Order value {3}, already ordered {4}).").format(
					label,
					_money(u.used_amount - u.before_amount, u.company),
					_money(max(max_amount - u.before_amount, 0), u.company),
					_money(u.limit_amount, u.company),
					_money(u.before_amount, u.company),
				)
			)
		elif percent_used(u) >= warning_percent():
			near.append(
				_("{0}: {1}% used after this order (balance qty {2}, value {3}).").format(
					label,
					flt(percent_used(u), 1),
					flt(max(u.limit_qty - u.used_qty, 0), 3) if u.limit_qty else "-",
					_money(max(u.limit_amount - u.used_amount, 0), u.company) if u.limit_amount else "-",
				)
			)

	if over:
		frappe.throw("<br>".join(over), title=_("Above Blanket Order Balance"))
	if near and not doc.flags.ignore_blanket_order_warning:
		frappe.msgprint(
			"<br>".join(near) + "<br><br>" + _("Warning from {0}% used (Buying Settings).").format(flt(warning_percent(), 1)),
			title=_("Blanket Order Nearly Used"),
			indicator="orange",
		)


def notify_blanket_order_usage(doc, method=None):
	"""PO submit: tell the Blanket Order's owner when this PO takes an item past the warning %."""
	threshold = warning_percent()
	for u in get_usage(doc).values():
		if percent_used(u, before=True) < threshold <= percent_used(u):
			owner = frappe.db.get_value("Blanket Order", u.blanket_order, "owner")
			users = {owner, doc.owner} - {None, "Administrator", "Guest"}
			if not users:
				continue
			from frappe.desk.doctype.notification_log.notification_log import enqueue_create_notification

			enqueue_create_notification(
				list(users),
				{
					"type": "Alert",
					"document_type": "Blanket Order",
					"document_name": u.blanket_order,
					"subject": _("Blanket Order {0}: {1} is {2}% used (Purchase Order {3})").format(
						u.blanket_order, u.item_code, flt(percent_used(u), 1), doc.name
					),
					"from_user": frappe.session.user,
				},
			)
