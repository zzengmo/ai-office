extends Node2D

var zoom := 1.0
var pan := Vector2.ZERO
var area := Rect2()

func layout(bounds: Rect2) -> void:
	area = bounds
	var fit := minf(area.size.x / 668, area.size.y / 400)
	scale = Vector2.ONE * fit * zoom
	var limit := Vector2(320, 194) * scale - area.size * 0.36
	limit = limit.max(Vector2(65, 40) * fit)
	pan = pan.clamp(-limit, limit)
	position = (bounds.get_center() + pan - Vector2(0,132) * scale).round()

func magnify(factor: float, cursor: Vector2) -> void:
	var before := zoom
	zoom = clampf(zoom * factor, 1, 3)
	var offset := cursor - area.get_center()
	pan = offset - (offset - pan) * (zoom / before)
	if zoom == 1:
		pan = Vector2.ZERO
	layout(area)
