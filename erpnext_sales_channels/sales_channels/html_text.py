# Copyright (c) 2026, Evgheni Nemerenco and contributors
# For license information, please see license.txt

from html.parser import HTMLParser

from bs4 import BeautifulSoup


BLOCK_TAGS = {
	"address",
	"article",
	"aside",
	"blockquote",
	"div",
	"dl",
	"fieldset",
	"figcaption",
	"figure",
	"footer",
	"form",
	"h1",
	"h2",
	"h3",
	"h4",
	"h5",
	"h6",
	"header",
	"hr",
	"main",
	"nav",
	"ol",
	"p",
	"pre",
	"section",
	"table",
	"ul",
}
HEADING_TAGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
SKIP_TAGS = {"script", "style"}


def clean_description_html(html):
	if not html:
		return ""

	soup = BeautifulSoup(html, "html.parser")
	for wrapper in soup.select("div.ql-editor"):
		wrapper.unwrap()
	return str(soup).strip()


def html_to_plain_text(html):
	if not html:
		return ""

	parser = PlainTextConverter()
	parser.feed(clean_description_html(html))
	parser.close()
	return parser.get_text()


class PlainTextConverter(HTMLParser):
	def __init__(self):
		super().__init__(convert_charrefs=True)
		self.parts = []
		self.list_stack = []
		self.skip_depth = 0
		self.blockquote_depth = 0
		self.link_href = None
		self.link_text = []
		self.in_link = False
		self.at_line_start = True

	def handle_starttag(self, tag, attrs):
		tag = tag.lower()
		if tag in SKIP_TAGS:
			self.skip_depth += 1
			return
		if self.skip_depth:
			return

		attrs = dict(attrs)
		if tag == "span" and "ql-ui" in (attrs.get("class") or "").split():
			self.skip_depth += 1
			return
		if tag == "br":
			self.parts.append("\n")
			self.at_line_start = True
			return
		if tag == "hr":
			self._blank_line()
			self._write("---")
			self._newline()
			return
		if tag in {"ul", "ol"}:
			self._newline()
			self.list_stack.append({"type": tag, "index": 0})
			return
		if tag == "li":
			self._newline()
			indent = "  " * max(len(self.list_stack) - 1, 0)
			self._write(indent + self._list_marker(attrs.get("data-list")))
			return
		if tag == "blockquote":
			self._newline()
			self.blockquote_depth += 1
			return
		if tag == "a":
			self.in_link = True
			self.link_href = (attrs.get("href") or "").strip()
			self.link_text = []
			return
		if tag in HEADING_TAGS:
			self._newline()
			return
		if tag in BLOCK_TAGS:
			self._newline()

	def handle_endtag(self, tag):
		tag = tag.lower()
		if self.skip_depth and (tag in SKIP_TAGS or tag == "span"):
			self.skip_depth -= 1
			return
		if self.skip_depth:
			return

		if tag == "a":
			text = "".join(self.link_text).strip()
			href = self.link_href or ""
			if href and href != text:
				self._write(f"{text} ({href})" if text else href)
			elif text:
				self._write(text)
			self.in_link = False
			self.link_href = None
			self.link_text = []
			return
		if tag in {"ul", "ol"}:
			if self.list_stack:
				self.list_stack.pop()
			self._newline()
			return
		if tag == "li":
			self._newline()
			return
		if tag == "blockquote":
			self.blockquote_depth = max(self.blockquote_depth - 1, 0)
			self._newline()
			return
		if tag in BLOCK_TAGS or tag in HEADING_TAGS:
			self._newline()

	def handle_data(self, data):
		if self.skip_depth or not data:
			return
		if self.in_link:
			self.link_text.append(data)
			return
		self._write(data)

	def get_text(self):
		lines = [line.rstrip() for line in "".join(self.parts).replace("\r\n", "\n").split("\n")]
		while lines and not lines[0].strip():
			lines.pop(0)
		while lines and not lines[-1].strip():
			lines.pop()
		return "\n".join(lines)

	def _list_marker(self, data_list):
		list_type = (data_list or "").strip().lower()
		if not list_type:
			list_type = "ordered" if self.list_stack and self.list_stack[-1]["type"] == "ol" else "bullet"

		if list_type == "ordered":
			if self.list_stack:
				self.list_stack[-1]["index"] += 1
				return f"{self.list_stack[-1]['index']}. "
			return "1. "
		if list_type == "checked":
			return "✓ "
		if list_type == "unchecked":
			return "◦ "
		return "• "

	def _write(self, text):
		if not text:
			return
		if self.blockquote_depth and self.at_line_start:
			self.parts.append("| " * self.blockquote_depth)
			self.at_line_start = False
		self.parts.append(text)
		self.at_line_start = text.endswith("\n")

	def _newline(self):
		if not self.parts:
			return
		if not "".join(self.parts).endswith("\n"):
			self.parts.append("\n")
		self.at_line_start = True

	def _blank_line(self):
		self._newline()
		current = "".join(self.parts)
		if current and not current.endswith("\n\n"):
			self.parts.append("\n")
		self.at_line_start = True
