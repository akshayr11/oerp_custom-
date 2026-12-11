# Copyright (c) 2026, akshay and contributors
# For license information, please see license.txt

"""Purchase Invoice: Direct Invoice booking.

Core's PurchaseInvoice.po_required() / pr_required() reject an invoice whose rows have no
Purchase Order / Purchase Receipt when Buying Settings > Purchase Order Required / Purchase
Receipt Required is "Yes" -- the only built-in way out is per Supplier. Ticking Direct Invoice
(custom_direct_invoice) on the invoice skips both checks for that one invoice; every other
invoice keeps core's behaviour unchanged.
"""

DIRECT_INVOICE_FIELD = "custom_direct_invoice"


class PurchaseInvoiceDirectMixin:
	"""Registered in hooks.py via extend_doctype_class for Purchase Invoice."""

	def po_required(self):
		if self.get(DIRECT_INVOICE_FIELD):
			return
		super().po_required()

	def pr_required(self):
		if self.get(DIRECT_INVOICE_FIELD):
			return
		super().pr_required()
