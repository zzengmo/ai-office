extends VBoxContainer

const UI = preload("res://Panels/Kit.gd")
const PALETTE := ["ff90b0","8fbbff","74e7c4","ffca76","bb9afc","7cdde7"]
var items: Array
var total := 0.0
var low := 0.0
var high := 0.0
var share_chart := false
var plot: Control
var reveal := 0.0

func render(rows: Array, budget := false) -> void:
	items = rows
	share_chart = budget
	add_theme_constant_override("separation",10)
	var known := 0
	for item in items:
		if item[1] == null:
			continue
		known += 1
		low = minf(low,item[1])
		high = maxf(high,item[1])
		total += item[1]
	if known == 0:
		UI.label(self,"표시할 수치가 없습니다.",15,UI.MUTED)
		return
	if budget and known < items.size():
		share_chart = false
		UI.paragraph(self,"일부 채널의 예산이 미집계 상태입니다.",UI.MUTED,14)
	plot = Control.new()
	plot.mouse_filter = Control.MOUSE_FILTER_IGNORE
	plot.custom_minimum_size.y = 152 if share_chart else 66*items.size()
	add_child(plot)
	plot.draw.connect(draw_chart)
	if share_chart:
		for i in items.size():
			var row := UI.row(self,8)
			UI.label(row,"●",16,PALETTE[i%PALETTE.size()])
			var title := UI.label(row,items[i][0],15,UI.INK,true)
			title.tooltip_text = title.text
			title.mouse_filter = Control.MOUSE_FILTER_PASS
			if total>0:
				UI.label(row,"%.1f%%" % (100.0*items[i][1]/total),14,UI.MUTED)
			UI.label(row,UI.money(items[i][1]),16)
	var tween := create_tween().set_trans(Tween.TRANS_CUBIC).set_ease(Tween.EASE_OUT)
	tween.tween_method(animate,0.0,1.0,0.48)

func animate(amount: float) -> void:
	reveal = amount
	plot.queue_redraw()

func draw_chart() -> void:
	if share_chart:
		draw_shares()
	else:
		draw_amounts()

func draw_shares() -> void:
	var center := plot.size/2
	var start := -PI/2
	var font := get_theme_default_font()
	plot.draw_arc(center,62,0,TAU,96,Color("393752"),16,true)
	for i in items.size():
		if total<=0 or items[i][1]<=0:
			continue
		var angle: float = TAU*reveal*items[i][1]/total
		var space := minf(0.025,angle*0.08) if items[i][1]<total else 0.0
		plot.draw_arc(center,62,start+space,start+angle-space,96,Color(PALETTE[i%PALETTE.size()]),16,true)
		start += angle
	var amount := UI.money(total)
	var font_size := 16
	while font_size>10 and font.get_string_size(amount,HORIZONTAL_ALIGNMENT_LEFT,-1,font_size).x>104:
		font_size -= 1
	plot.draw_string(font,Vector2(0,center.y-6),"월 총예산",HORIZONTAL_ALIGNMENT_CENTER,plot.size.x,14,Color(UI.MUTED))
	plot.draw_string(font,Vector2(0,center.y+16),amount,HORIZONTAL_ALIGNMENT_CENTER,plot.size.x,font_size,Color(UI.INK))

func draw_amounts() -> void:
	var font := get_theme_default_font()
	var unit := plot.size.x/maxf(1,high-low)
	var baseline := -low*unit
	for i in items.size():
		var item: Array = items[i]
		var y := 66.0*i
		var color := Color(item[2] if item.size() > 2 else PALETTE[i % PALETTE.size()])
		if item[1]!=null and item[1]<0:
			color = Color(UI.BAD)
		var value := UI.money(item[1])
		var reserved := font.get_string_size(value,HORIZONTAL_ALIGNMENT_LEFT,-1,17).x+10
		plot.draw_string(font,Vector2(0,y+20),item[0],HORIZONTAL_ALIGNMENT_LEFT,plot.size.x-reserved,16,Color(UI.INK))
		plot.draw_string(font,Vector2(0,y+20),value,HORIZONTAL_ALIGNMENT_RIGHT,plot.size.x,17,color)
		plot.draw_rect(Rect2(0,y+32,plot.size.x,13),Color("38364f"))
		if item[1]!=null:
			var length: float = item[1]*unit*reveal
			plot.draw_rect(Rect2(baseline+minf(length,0),y+32,absf(length),13),color)
		if low<0:
			plot.draw_line(Vector2(baseline,y+27),Vector2(baseline,y+50),Color(UI.INK),2)
