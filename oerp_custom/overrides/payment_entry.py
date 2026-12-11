# Copyright (c) 2026, akshay and contributors
# For license information, please see license.txt

"""Payment Entry: naming series by Payment Type.

    Pay               -> ACC-PAY-.YYYY.-.#####
    Receive           -> ACC-REC-.YYYY.-.#####
    Internal Transfer -> ACC-PAY-.YYYY.-.##### (same as Pay)

ACC-PAY-.YYYY.-.##### shares its counter with core's own default ACC-PAY-.YYYY.- (both resolve
to prefix ACC-PAY-<year>- with 5 digits), so existing payments carry on in sequence.

Set server-side in before_insert so every route (form, Get Payment Entry from an invoice, API,
import) gets it; the form only mirrors it (public/js/payment_entry.js).
"""

import frappe
from frappe import _

# Keep in sync with PE_SERIES in public/js/payment_entry.js
PAYMENT_ENTRY_SERIES = {
	"Pay": "ACC-PAY-.YYYY.-.#####",
	"Receive": "ACC-REC-.YYYY.-.#####",
}
DEFAULT_SERIES = "ACC-PAY-.YYYY.-.#####"


def before_insert_payment_entry(doc, method=None):
	# Frappe names the doc right after before_insert, so set the series here.
	doc.naming_series = PAYMENT_ENTRY_SERIES.get(doc.payment_type, DEFAULT_SERIES)


def validate_payment_type_locked(doc, method=None):
	# The name is fixed at insert; switching Pay <-> Receive later would mismatch it.
	if doc.is_new() or not doc.has_value_changed("payment_type"):
		return
	before = doc.get_doc_before_save()
	old_series = PAYMENT_ENTRY_SERIES.get(before.payment_type, DEFAULT_SERIES) if before else None
	if old_series != PAYMENT_ENTRY_SERIES.get(doc.payment_type, DEFAULT_SERIES):
		frappe.throw(
			_("Payment Type cannot be changed from {0} to {1} after saving: it decides the series ({2}). "
			  "Create a new Payment Entry instead.").format(
				frappe.bold(before.payment_type), frappe.bold(doc.payment_type), doc.name
			)
		)
