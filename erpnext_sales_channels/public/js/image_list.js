frappe.provide("erpnext_sales_channels");

erpnext_sales_channels.set_list_column_labels = function (listview, labels) {
	(listview.columns || []).forEach((column) => {
		if (column.df && labels[column.df.fieldname]) {
			column.df = Object.assign({}, column.df, { label: labels[column.df.fieldname] });
		}
	});

	if (listview.render_header) {
		listview.render_header(true);
	}
};

erpnext_sales_channels.patch_image_view_details = function (doctype, get_lines, extra_fields) {
	const apply_patch = () => {
		if (!frappe.views || !frappe.views.ImageView) {
			return false;
		}

		const proto = frappe.views.ImageView.prototype;
		proto._catalog_image_details = proto._catalog_image_details || {};
		if (proto._catalog_image_details[doctype]) {
			return true;
		}

		const previous_details = proto.item_details_html;
		proto.item_details_html = function (item) {
			if (this.doctype !== doctype) {
				return previous_details.call(this, item);
			}

			const lines = (get_lines(item) || []).filter(Boolean);
			const items_html = lines
				.map((value, index) => {
					const escaped = frappe.utils.escape_html(value);
					return index === 0
						? `<li>${escaped}</li>`
						: `<li class="text-muted">${escaped}</li>`;
				})
				.join("");

			return `<div><ul class="list-unstyled image-view-info">${items_html}</ul></div>`;
		};

		if (extra_fields && extra_fields.length) {
			const previous_fields = proto.set_fields;
			proto.set_fields = function () {
				previous_fields.call(this);
				if (this.doctype === doctype) {
					this.fields = this.fields.concat(extra_fields);
				}
			};
		}

		proto._catalog_image_details[doctype] = true;
		return true;
	};

	if (!apply_patch()) {
		frappe.after_ajax(apply_patch);
	}
};
