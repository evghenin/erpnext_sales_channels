frappe.provide("erpnext_sales_channels.content_tabs");

erpnext_sales_channels.content_tabs.keep_single_cover = function (frm, table_field, cdn) {
	const row = (frm.doc[table_field] || []).find((item) => item.name === cdn);
	if (!row || !is_checked(row.is_cover)) {
		return;
	}

	(frm.doc[table_field] || []).forEach((item) => {
		if (item.name !== cdn) {
			item.is_cover = 0;
		}
	});
	frm.refresh_field(table_field);
};

erpnext_sales_channels.content_tabs.set_item_image_options = async function (frm, table_field, item_code) {
	const grid = frm.fields_dict[table_field]?.grid;
	if (!grid) {
		return;
	}

	let options = "";
	if (item_code) {
		const response = await frappe.call({
			method: "erpnext_sales_channels.sales_channels.content.get_item_image_options",
			args: { item_code },
		});
		options = (response.message || []).map((row) => row.file_url).join("\n");
	}

	grid.update_docfield_property("image", "options", options);
	grid.refresh();
};

erpnext_sales_channels.content_tabs.render_item_content = async function (frm) {
	const languages = await get_languages();
	const defaults = {};
	render_tabs(frm, "content_html", "translations", languages, defaults, false);
	frm._content_tab_sync = () => sync_table(frm, "translations", languages, false);
};

erpnext_sales_channels.content_tabs.render_channel_item = async function (frm) {
	if (!frm.doc.sales_channel) {
		return;
	}

	const languages = await get_languages(frm.doc.sales_channel);
	const defaults = await get_default_content(frm.doc.item_code);
	frm._default_content = defaults;
	render_tabs(frm, "content_html", "content_translations", languages, defaults.translations, true);
	frm._content_tab_sync = () => sync_table(frm, "content_translations", languages, true);
	frm.fields_dict.content_images?.grid?.refresh();
};

function get_languages(sales_channel) {
	return frappe
		.call({
			method: "erpnext_sales_channels.sales_channels.languages.get_active_languages",
			args: { sales_channel: sales_channel || null },
		})
		.then((r) => r.message || []);
}

async function get_default_content(item_code) {
	if (!item_code || !(await frappe.db.exists("Item Content", item_code))) {
		return { translations: {}, images: [] };
	}

	const doc = await frappe.db.get_doc("Item Content", item_code);
	const translations = {};
	(doc.translations || []).forEach((row) => {
		translations[row.language] = row;
	});
	return { translations, images: doc.images || [] };
}

function render_tabs(frm, html_field, table_field, languages, defaults, inherited) {
	const wrapper = frm.fields_dict[html_field]?.$wrapper;
	if (!wrapper) {
		return;
	}

	const rows = {};
	(frm.doc[table_field] || []).forEach((row) => {
		rows[row.language] = row;
	});

	const tabs = languages
		.map(
			(language, index) =>
				`<button type="button" class="btn btn-sm ${index === 0 ? "btn-primary" : "btn-default"} language-tab" data-language="${frappe.utils.escape_html(language)}">${frappe.utils.escape_html(language)}</button>`
		)
		.join(" ");

	const panels = languages
		.map((language, index) => {
			const row = rows[language] || {};
			const fallback = defaults[language] || {};
			const name_from_default = inherited ? is_checked(row.use_default_item_name ?? 1) : 0;
			const description_from_default = inherited ? is_checked(row.use_default_description ?? 1) : 0;
			const item_name = name_from_default ? fallback.item_name || "" : row.item_name || "";
			const description = description_from_default ? fallback.description || "" : row.description || "";

			return `
				<div class="language-panel" data-language="${frappe.utils.escape_html(language)}" style="${index ? "display:none" : ""}">
					${inherited ? checkbox("use_default_item_name", language, name_from_default, __("Item Name From Default")) : ""}
					<div class="form-group">
						<label class="control-label">${__("Item Name")}</label>
						<input class="form-control item-name-input" data-language="${frappe.utils.escape_html(language)}" value="${frappe.utils.escape_html(item_name)}" ${name_from_default ? "disabled" : ""}>
					</div>
					${inherited ? checkbox("use_default_description", language, description_from_default, __("Description From Default")) : ""}
					<div class="form-group">
						<label class="control-label">${__("Description")}</label>
						<div class="description-editor" data-language="${frappe.utils.escape_html(language)}"></div>
					</div>
				</div>`;
		})
		.join("");

	wrapper.html(`
		<div class="sales-channel-content">
			<div class="btn-group" style="margin-bottom: 12px;">${tabs}</div>
			${panels || `<div class="text-muted">${__("Add active languages first.")}</div>`}
		</div>
	`);

	languages.forEach((language) => {
		const row = rows[language] || {};
		const fallback = defaults[language] || {};
		const description_from_default = inherited ? is_checked(row.use_default_description ?? 1) : 0;
		const description = description_from_default ? fallback.description || "" : row.description || "";
		const $editor = wrapper.find(`.description-editor[data-language="${css_escape(language)}"]`);
		const control = frappe.ui.form.make_control({
			parent: $editor,
			df: {
				fieldtype: "Text Editor",
				fieldname: `description_${language}`,
				read_only: description_from_default,
			},
			render_input: true,
		});
		control.set_value(description);
		$editor.data("control", control);
	});

	wrapper.find(".language-tab").on("click", function () {
		const language = $(this).data("language");
		wrapper.find(".language-tab").removeClass("btn-primary").addClass("btn-default");
		$(this).removeClass("btn-default").addClass("btn-primary");
		wrapper.find(".language-panel").hide();
		wrapper.find(`.language-panel[data-language="${css_escape(language)}"]`).show();
	});

	wrapper.find(".item-name-input, .inherit-check").on("change input", () => frm.dirty());
	wrapper.find(".description-editor").on("change keyup", () => frm.dirty());

	if (!inherited) {
		return;
	}

	wrapper.find(".inherit-check").on("change", function () {
		const language = $(this).data("language");
		const field = $(this).data("field");
		const checked = $(this).is(":checked");
		const fallback = defaults[language] || {};
		const panel = wrapper.find(`.language-panel[data-language="${css_escape(language)}"]`);

		if (field === "use_default_item_name") {
			const input = panel.find(".item-name-input");
			if (checked) {
				input.val(fallback.item_name || "").prop("disabled", true);
			} else {
				input.val(fallback.item_name || "").prop("disabled", false);
			}
		}

		if (field === "use_default_description") {
			const control = panel.find(".description-editor").data("control");
			if (!control) {
				return;
			}
			control.df.read_only = checked;
			control.refresh();
			control.set_value(fallback.description || "");
		}
	});
}

function sync_table(frm, table_field, languages, inherited) {
	const wrapper = frm.fields_dict[inherited ? "content_html" : "content_html"].$wrapper;
	const existing = {};
	(frm.doc[table_field] || []).forEach((row) => {
		existing[row.language] = row;
	});

	frm.clear_table(table_field);
	const active = new Set(languages);
	languages.forEach((language) => {
		const panel = wrapper.find(`.language-panel[data-language="${css_escape(language)}"]`);
		const previous = existing[language] || {};
		const values = { language };

		if (inherited) {
			values.use_default_item_name = panel.find('[data-field="use_default_item_name"]').is(":checked")
				? 1
				: 0;
			values.use_default_description = panel.find('[data-field="use_default_description"]').is(
				":checked"
			)
				? 1
				: 0;
			values.item_name = values.use_default_item_name ? "" : panel.find(".item-name-input").val();
			const control = panel.find(".description-editor").data("control");
			values.description = values.use_default_description ? "" : control ? control.get_value() : "";
		} else {
			values.item_name = panel.find(".item-name-input").val();
			const control = panel.find(".description-editor").data("control");
			values.description = control ? control.get_value() : previous.description || "";
		}

		frm.add_child(table_field, values);
	});

	Object.keys(existing).forEach((language) => {
		if (active.has(language)) {
			return;
		}

		const previous = existing[language];
		const values = {
			language: previous.language,
			item_name: previous.item_name,
			description: previous.description,
		};
		if (inherited) {
			values.use_default_item_name = previous.use_default_item_name;
			values.use_default_description = previous.use_default_description;
		}
		frm.add_child(table_field, values);
	});
}

function checkbox(field, language, checked, label) {
	return `
		<div class="checkbox">
			<label>
				<input type="checkbox" class="inherit-check" data-field="${field}" data-language="${frappe.utils.escape_html(language)}" ${checked ? "checked" : ""}>
				${label}
			</label>
		</div>`;
}

function css_escape(value) {
	return String(value).replace(/"/g, '\\"');
}

function is_checked(value) {
	return parseInt(value, 10) ? 1 : 0;
}
