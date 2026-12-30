frappe.ui.form.on("Item Content", {
	refresh(frm) {
		erpnext_sales_channels.content_tabs.set_item_image_options(frm, "images", frm.doc.item);
		erpnext_sales_channels.content_tabs.render_item_content(frm);
	},

	item(frm) {
		erpnext_sales_channels.content_tabs.set_item_image_options(frm, "images", frm.doc.item);
	},

	validate(frm) {
		if (frm._content_tab_sync) {
			frm._content_tab_sync();
		}
	},

	images_add(frm) {
		const rows = frm.doc.images || [];
		if (rows.length === 1) {
			rows[0].is_cover = 1;
			frm.refresh_field("images");
		}
	},
});

frappe.ui.form.on("Item Content Image", {
	is_cover(frm, cdt, cdn) {
		erpnext_sales_channels.content_tabs.keep_single_cover(frm, "images", cdn);
	},
});
