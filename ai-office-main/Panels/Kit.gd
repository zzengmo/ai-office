extends RefCounted

const INK := "fff8f3"
const MUTED := "b9b9d6"
const MINT := "70f0ce"
const EDGE := "494468"
const CARD := "292843"
const BAD := "ff9d9d"

static func style(bg: String, radius := 10, edge := "", pad := 0) -> StyleBoxFlat:
	var box := StyleBoxFlat.new()
	box.bg_color = Color(bg)
	box.set_corner_radius_all(radius)
	if edge:
		box.border_color = Color(edge)
		box.set_border_width_all(1)
	box.content_margin_left = pad
	box.content_margin_right = pad
	box.content_margin_top = pad
	box.content_margin_bottom = pad
	return box

static func mount(parent: Node, child: Control, expand := false) -> void:
	parent.add_child(child)
	if expand:
		child.size_flags_horizontal = Control.SIZE_EXPAND_FILL

static func row(parent: Node, gap := 10, expand := false) -> HBoxContainer:
	var child := HBoxContainer.new()
	child.add_theme_constant_override("separation",gap)
	mount(parent,child,expand)
	return child

static func col(parent: Node, gap := 12) -> VBoxContainer:
	var child := VBoxContainer.new()
	child.add_theme_constant_override("separation",gap)
	mount(parent,child,true)
	return child

static func panel(parent: Node, bg := CARD, pad := 16, radius := 14) -> PanelContainer:
	var child := PanelContainer.new()
	var frame := style(bg,radius,EDGE,pad)
	frame.shadow_color = Color("07092145")
	frame.shadow_size = 4
	frame.shadow_offset = Vector2(0,3)
	child.add_theme_stylebox_override("panel",frame)
	mount(parent,child,true)
	return child

static func label(parent: Node, text: String, size := 16, color := INK, expand := false) -> Label:
	var child := Label.new()
	child.text = text
	child.add_theme_font_size_override("font_size",size)
	child.add_theme_color_override("font_color",Color(color))
	child.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	child.mouse_filter = Control.MOUSE_FILTER_IGNORE
	mount(parent,child,expand)
	if expand:
		child.clip_text = true
		child.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
	return child

static func paragraph(parent: Node, text: String, color := INK, size := 16) -> Label:
	var child := label(parent,text,size,color)
	child.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	child.add_theme_constant_override("line_spacing",5)
	return child

static func decorate(button: Button, primary := false, pad := 14) -> void:
	button.mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND
	button.custom_minimum_size.y = 40
	button.add_theme_font_size_override("font_size",16)
	button.add_theme_color_override("font_color",Color("102b32" if primary else INK))
	button.add_theme_color_override("font_hover_color",Color("102b32" if primary else MINT))
	button.add_theme_color_override("font_pressed_color",Color("102b32" if primary else MINT))
	for key in ["normal","hover","pressed","disabled"]:
		var bg := MINT if primary else "30304f"
		if key == "hover" or key == "pressed":
			bg = "a7f6d9" if primary else "46406a"
		if key == "disabled":
			bg = "22223d"
		var box := style(bg,8)
		box.border_color = Color("48bdab" if primary else "17182e")
		box.border_width_bottom = 1 if key=="pressed" else 3
		box.content_margin_left = pad
		box.content_margin_right = pad
		button.add_theme_stylebox_override(key,box)
	button.add_theme_stylebox_override("focus",style("00000000",9,MINT))

static func button(parent: Node, text: String, action: Callable, primary := false, pad := 14) -> Button:
	var child := Button.new()
	child.text = text
	decorate(child,primary,pad)
	child.pressed.connect(action)
	mount(parent,child)
	return child

static func field(parent: Node, hint: String, value := "") -> LineEdit:
	var child := LineEdit.new()
	child.placeholder_text = hint
	child.text = value
	child.max_length = 1000
	child.keep_editing_on_text_submit = true
	child.focus_exited.connect(commit.bind(child))
	child.custom_minimum_size.y = 46
	child.add_theme_stylebox_override("normal",style("181831",9,EDGE,10))
	child.add_theme_stylebox_override("focus",style("00000000",9,MINT))
	child.add_theme_color_override("font_placeholder_color",Color("99acc7"))
	child.add_theme_font_size_override("font_size",17)
	mount(parent,child,true)
	return child

static func commit(input: LineEdit) -> String:
	if input.has_ime_text():
		input.apply_ime()
	return input.text.strip_edges()

static func empty(parent: Node) -> void:
	for child in parent.get_children():
		parent.remove_child(child)
		child.queue_free()

static func group(digits: String) -> String:
	var parts := digits.split(".")
	var whole := parts[0]
	var result := ""
	while whole.length() > 3:
		result = "," + whole.right(3) + result
		whole = whole.left(-3)
	return whole + result + ("."+parts[1] if parts.size() > 1 else "")

static func quantity(value: Variant, unit: String) -> String:
	if value == null:
		return "미확인"
	return ("-" if value < 0 else "") + group(str(abs(value)).trim_suffix(".0")) + unit

static func percent(ratio: float) -> String:
	return quantity(snappedf(ratio*100.0,0.1),"%")

static func money(value: Variant) -> String:
	return quantity(value,"원")

static func numeric(parent: Node, hint: String, unit: String) -> LineEdit:
	var line := row(parent,6,true)
	var input := field(line,hint)
	label(line,unit,15,MUTED)
	input.set_meta("unit",unit)
	input.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
	input.text_changed.connect(format_input.bind(input,unit))
	input.gui_input.connect(numeric_key.bind(input))
	return input

static func numeric_key(event: InputEvent, input: LineEdit) -> void:
	if not event is InputEventKey or not event.pressed or input.has_ime_text():
		return
	if event.is_action_pressed("ui_paste"):
		var clip := DisplayServer.clipboard_get().strip_edges().trim_suffix(input.get_meta("unit")).strip_edges()
		var valid := RegEx.create_from_string("^(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)$")
		input.accept_event()
		if valid.search(clip) == null or clip.replace(",","").length() > 15:
			input.tooltip_text = "0 이상의 정수와 올바른 천 단위 쉼표만 사용할 수 있어요."
			input.add_theme_color_override("font_color",Color(BAD))
			return
		input.delete_selection()
		input.insert_text_at_caret(clip.replace(",",""))
		return
	if input.has_selection():
		return
	var pos := input.caret_column
	if event.keycode==KEY_BACKSPACE and pos>0 and input.text[pos-1]==",":
		input.caret_column -= 1
	elif event.keycode==KEY_DELETE and pos<input.text.length() and input.text[pos]==",":
		input.caret_column += 1

static func number(input: LineEdit) -> String:
	var text := commit(input)
	var raw := text.replace(",","")
	if text.is_empty():
		return ""
	if raw.length() > 15 or not raw.is_valid_int() or raw.left(1) in ["-","+"] or (text != raw and text != group(raw)):
		input.grab_focus()
		return "invalid"
	return raw

static func format_input(text: String, input: LineEdit, unit: String) -> void:
	if input.has_ime_text():
		return
	input.remove_theme_color_override("font_color")
	input.tooltip_text = ""
	var raw := text.replace(",","").strip_edges().trim_suffix(unit).strip_edges()
	if raw.length() > 15 or (raw != "" and (not raw.is_valid_int() or raw.begins_with("-") or raw.begins_with("+"))):
		input.add_theme_color_override("font_color",Color(BAD))
		return
	var pos := input.caret_column
	var remaining := text.substr(pos).replace(",","").replace(unit,"").strip_edges().length()
	while raw.length()>1 and raw.begins_with("0"):
		raw = raw.substr(1)
	var formatted := group(raw) if raw else ""
	if formatted == text:
		return
	pos = formatted.length()
	while remaining > 0 and pos > 0:
		pos -= 1
		if formatted[pos] != ",":
			remaining -= 1
	input.text = formatted
	input.caret_column = pos

static func icon(button: Button, name: String) -> void:
	button.icon = load("res://Assets/ui_"+name+".png")
	button.add_theme_constant_override("h_separation",9)

static func portrait(parent: Node, index: int, extent: int, color: String) -> void:
	var holder := PanelContainer.new()
	holder.add_theme_stylebox_override("panel",style(color+"25",9,color+"80",2))
	holder.custom_minimum_size = Vector2(extent,extent)
	holder.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	holder.mouse_filter = Control.MOUSE_FILTER_IGNORE
	parent.add_child(holder)
	var picture := TextureRect.new()
	picture.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	picture.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
	picture.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var tile := AtlasTexture.new()
	tile.atlas = preload("res://Characters/Developer.gd").texture() if index == 5 else load("res://Assets/employee%d.png" % index)
	tile.region = Rect2(6,1,36,36)
	picture.texture = tile
	holder.add_child(picture)
