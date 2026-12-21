extends RefCounted

# Waypoints run from each seat through the gaps in the partitions.
const ROUTES := [
	[Vector2(3.5,11), Vector2(7,11), Vector2(8,10)],
	[Vector2(11,3.5), Vector2(11,7), Vector2(10,8)],
	[Vector2(9.5,17), Vector2(9.5,14), Vector2(9.5,11)],
	[Vector2(17,9.5), Vector2(14,9.5), Vector2(11,9.5)],
	[Vector2(13,13), Vector2(11.5,11.5)],
	[Vector2(7.4,7.4),Vector2(8.6,8.6)]
]

static func iso(cell: Vector2) -> Vector2:
	return Vector2((cell.x - cell.y) * 16, (cell.x + cell.y) * 8)

static func seat(index: int) -> Vector2:
	return iso(ROUTES[index][0])

static func travel(people: Array, pair: Array, returning: bool) -> void:
	for i in 2:
		var index: int = pair[i]
		var points := []
		for cell in ROUTES[index]:
			points.append(iso(cell))
		var left: bool = pair[0] % 2 == 0
		points.append(Vector2(-16 if (i == 0) == left else 16, 150))
		if returning:
			points.reverse()
			points[-1] = people[index].work_position()
		points.pop_front()
		var wait := randf_range(0.22,0.46) if i == (0 if returning else 1) else 0.0
		people[index].walk(points, "carry" if i == 0 and not returning else "walk",wait)


# These two routes enter the lounge through the doors at (4, 6.5) and (6.5, 4).
static func coffee(index: int) -> Array:
	var stops := [Vector2(4,9),Vector2(4,6.5),Vector2(3.3,4.7)]
	var path := []
	for cell in stops:
		path.append(iso(cell if index==0 else Vector2(cell.y,cell.x)))
	return path

static func visit(index: int, place: String) -> Array:
	if index == 5:
		return [iso(Vector2(8.6,8.6)),Vector2(21,151)] if place == "hall" else [iso(Vector2(7.1,8.4))]
	if place == "lounge":
		return coffee(index)
	if index == 4:
		return [Vector2(0,179)] if place == "hall" else meeting(0).slice(2)
	var side := -1 if index%2 == 0 else 1
	if place == "hall":
		return [iso(ROUTES[index][1]),Vector2(25*side,151)]
	# Stop beside the planning board, safe or camera in the employee's room.
	var stops := [Vector2(3.5,9.2),Vector2(2.3,8.5)] if index < 2 else [Vector2(9.5,15.5)]
	var points := []
	for cell in stops:
		points.append(iso(cell if side == -1 else Vector2(cell.y,cell.x)))
	return points

static func meeting(index: int) -> Array:
	var points := []
	if index == 5:
		return [iso(Vector2(10.0,10.0)),iso(Vector2(13.0,11.8)),iso(Vector2(15.6,13.5))]
	if index == 4:
		return [iso(Vector2(13.6,13.6))]
	var stops := [Vector2(12,14.5),Vector2(13.4,15.2),Vector2(13.8,17.4)]
	if index < 2:
		stops = [Vector2(7,11),Vector2(10.5,12.5)] + stops
	else:
		stops = [Vector2(10,14.5)] + stops + [Vector2(14.8,18.9),Vector2(17.1,19.1)]
	for cell in stops:
		points.append(iso(cell if index%2==0 else Vector2(cell.y,cell.x)))
	return points

# Reverse only the part of the route already walked when a project interrupts a break.
static func return_from(person, stops: Array, action := "back", wait := 0.0) -> void:
	var route := [person.seat] + stops.slice(0,stops.size()-person.path.size())
	route.reverse()
	if route and person.position.is_equal_approx(route[0]):
		route.pop_front()
	person.walk(route,action,wait)
