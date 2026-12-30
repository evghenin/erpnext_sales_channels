frappe.ui.form.on("Item", {
	refresh(frm) {
		if (frm.is_new()) {
			return;
		}

		frm.add_custom_button(__("Item Content"), async () => {
			const exists = await frappe.db.exists("Item Content", frm.doc.name);
			if (exists) {
				frappe.set_route("Form", "Item Content", frm.doc.name);
				return;
			}

			frappe.new_doc("Item Content", {
				item: frm.doc.name,
				item_name: frm.doc.item_name,
			});
		});
	},
});
