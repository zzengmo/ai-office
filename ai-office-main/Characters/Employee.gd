extends Node2D

const FRAMES := 14
var sprite := Sprite2D.new()
var role: int
var status := "idle"
var motion := ""
var elapsed := 0.0
var selected := false
var path: Array = []
var seat := Vector2.ZERO
var paper := Sprite2D.new()
var distance_walked := 0.0
var speed := 0.0
var pace := 1.0
var departure := 0.0
var gesture_in := 0.0
var gesture_left := 0.0
var gesture_frame := 0
var blink_in := 0.0
var effect_time := 0.0

func setup(index: int) -> void:
	role = index
	sprite.texture = preload("res://Characters/Developer.gd").texture() if role == 5 else load("res://Assets/employee%d.png" % role)
	sprite.hframes = FRAMES
	sprite.vframes = 2
	sprite.position.y = -22
	sprite.flip_h = role % 2 == 0
	add_child(sprite)
	paper.texture = preload("res://Assets/ui_doc.png")
	paper.scale = Vector2.ONE*0.56
	paper.hide()
	add_child(paper)
	elapsed = randf_range(0,10)
	pace = [1.03,0.94,0.9,1.08,0.98,1.1][index]
	gesture_in = randf_range(1.2,7.0)
	blink_in = randf_range(0.3,4.5)

func walk(points: Array, action := "walk", wait := 0.0) -> void:
	path = points.duplicate()
	motion = action
	distance_walked = 0.0
	speed = 0.0
	departure = wait
	gesture_left = 0.0

func set_work(next: String, immediate: bool) -> void:
	if next == status:
		return
	status = next
	queue_redraw()
	gesture_left = 0.0
	if next == "completed" and not immediate:
		gesture_frame = 7
		gesture_left = randf_range(0.9,1.6)
	if motion and motion != "seat":
		return
	resume(immediate)

func resume(immediate := false) -> void:
	path.clear()
	motion = ""
	var target := work_position()
	if immediate:
		position = target
	elif not position.is_equal_approx(target):
		walk([target],"seat")

func work_position() -> Vector2:
	if status == "running" and role < 4:
		return seat + Vector2(-9 if role % 2 == 0 else 9, -2)
	return seat

func _draw() -> void:
	draw_set_transform(Vector2.ZERO, 0, Vector2(1, 0.45))
	draw_circle(Vector2.ZERO, 14, Color("281d4566"))
	draw_circle(Vector2.ZERO, 9, Color("281d4566"))
	if selected:
		draw_arc(Vector2.ZERO, 17, 0, TAU, 32, Color("fff5a7"), 2.0)

	if status == "running" and motion == "":
		draw_set_transform(Vector2(-17 if role%2 == 0 else 17,-29),0)
		var tint := Color(["65edc6","91caff","ffcc72","ff98b2","d0b1ff","66e5fb"][role])
		draw_rect(Rect2(-8,-7,16,14),Color("181831ed"))
		if role == 0:
			var lens := Vector2(sin(elapsed*3)*2,-1)
			draw_arc(lens,3,0,TAU,16,tint,1.4)
			draw_line(lens+Vector2(2,2),lens+Vector2(5,5),tint,2)
		elif role in [1,2,3]:
			for column in 3:
				var h := 3+floorf((1+sin(elapsed*4+column))*3)
				draw_rect(Rect2(-6+column*4,5-h,3,h),tint)
		else:
			for row in 3:
				draw_rect(Rect2(-5,-4+row*4,3+fmod(elapsed*9+row*3,8),2),tint)
	if motion == "coffee":
		var side := -1 if sprite.flip_h else 1
		draw_set_transform(Vector2(side*10,-22),0)
		for i in 3:
			var height := fmod(effect_time*13+i*5,15)
			var alpha := 1.0-height/15
			draw_rect(Rect2(sin(height*0.6)*1.5,-height,2,2),Color(1,0.94,0.83,alpha))
	if motion == "celebrate":
		draw_set_transform(Vector2.ZERO,0)
		for i in 5:
			var wave := fmod(effect_time*1.3+0.2*i+0.14*role,1.0)
			var angle := -PI*0.9+i*0.2*PI
			var center := Vector2(0,-25)+Vector2.from_angle(angle)*(20+wave*19)
			var radius := 3*sin(PI*wave)
			var tint := Color("fff2a2") if i%2 else Color("fff8e7")
			draw_rect(Rect2(center-Vector2(radius,0),Vector2(radius*2,1)),tint)
			draw_rect(Rect2(center-Vector2(0,radius),Vector2(1,radius*2)),tint)

func desk_frame(delta: float) -> int:
	sprite.flip_h = role % 2 == 0
	if status == "running":
		return 3 + int(elapsed * 6) % 2
	if status == "failed":
		return 9
	gesture_in -= delta
	if gesture_in <= 0 and gesture_left <= 0:
		gesture_frame = [12,12,7,10].pick_random() if status != "queued" else 12
		gesture_left = randf_range(1.1,2.6)
		gesture_in = randf_range(6,13)
	if gesture_left > 0:
		return gesture_frame
	return 8 if blink_in < 0.14 else 0

func still_frame(delta: float) -> int:
	match motion:
		"send": return 5
		"receive": return 6
		"coffee": return 10
		"talk": return 11 if sin(elapsed*12)>0 else 0
		"celebrate": return 13 if sin(elapsed*14)>0 else 11
		"read","carry": return 12
		"inspect": return FRAMES
		"listen": return 7 if sin(elapsed*3)>0.6 else 0
		"": return desk_frame(delta)
	return 8 if blink_in < 0.14 else 0

func advance_walk(delta: float) -> float:
	var offset: Vector2 = path.front() - position
	if absf(offset.x) > 0.1:
		sprite.flip_h = offset.x < 0
	var leisurely := motion in ["stroll","stroll_back"]
	var cruise := (54.0 if leisurely else 96.0)*pace
	var acceleration := cruise*5.5
	# Slow down at the destination, keeping momentum through doorways.
	var target := cruise
	if path.size() == 1:
		target = minf(cruise,sqrt(2*acceleration*offset.length()))
	speed = move_toward(speed,target,acceleration*delta)
	var previous := position
	position = position.move_toward(path.front(),speed*delta)
	distance_walked += position.distance_to(previous)
	var stride := distance_walked/14.0
	sprite.frame = [0,1,0,2][int(stride*2)%4] + (FRAMES if offset.y < 0 else 0)
	if position.is_equal_approx(path.front()):
		path.pop_front()
		if motion == "seat" and not path:
			motion = ""
	return -absf(sin(stride*PI))*1.7*minf(1.0,speed/cruise*2)

func _process(delta: float) -> void:
	elapsed += delta
	blink_in -= delta
	if blink_in <= 0:
		blink_in = randf_range(2.2,5.5)
	gesture_left -= delta
	departure -= delta
	if status == "running":
		queue_redraw()
	if motion in ["coffee","celebrate"] or effect_time > 0:
		effect_time = effect_time+delta if motion in ["coffee","celebrate"] else 0.0
		queue_redraw()
	var bob := 0.0
	paper.visible = motion == "carry" and not path.is_empty() and departure <= 0
	if path and departure <= 0:
		bob = advance_walk(delta)
	else:
		sprite.frame = still_frame(delta)
		bob = roundf(sin(elapsed*3.2+role)*0.65)
		if motion == "celebrate":
			bob = -absf(sin(elapsed*7+role))*5
	sprite.position.y = -22 + roundf(bob)
	if paper.visible:
		paper.position = Vector2(-11 if sprite.flip_h else 11, sprite.position.y+6)
