extends RefCounted

# 14 actions, front/back, in the same 48 x 50 cells as the office cast.
static var atlas: Texture2D
const INK := "191632"
const HAIR := "264064"
const TEAL := "23c5b5"
const LIGHT := "8dffe2"
const SKIN := "ffca92"

static func texture() -> Texture2D:
	if atlas:
		return atlas
	var sheet := Image.create(672,100,false,Image.FORMAT_RGBA8)
	for side in 2:
		for pose in 14:
			var x := pose * 48
			var y := side * 50
			var block := func(a:int,b:int,w:int,h:int,c:String):
				sheet.fill_rect(Rect2i(x+a,y+b,w,h),Color(c))
			for i in 2:
				var leg := 17+i*9
				var step := 0 if pose not in [1,2] else (2 if pose==i+1 else -2)
				block.call(leg,34,7,9+step,INK)
				block.call(leg+1,35,4,5+step,"435079")
				block.call(leg+1,40+step,6,2,"ebeafa")
			block.call(15,24,19,13,INK)
			block.call(16,26,17,9,"107c86")
			block.call(18,27,13,7,TEAL)
			block.call(21,27,7,2,HAIR)
			block.call(21,30,1,3,LIGHT)
			block.call(27,30,1,3,LIGHT)
			for i in 2:
				var arm := 11+i*21
				var lift := 10 if pose==13 or (i==1 and pose in [5,7,11]) else (4 if pose in [3,4,6,10,12] else 0)
				if pose in [1,2]:
					lift = 3 if pose==2-i else 0
				block.call(arm,26-lift,6,10,INK)
				block.call(arm+1,27-lift,4,5,TEAL)
				block.call(arm+1,32-lift,4,3,SKIN)
			block.call(13,9,23,15,INK)
			block.call(16,6,17,20,INK)
			block.call(19,4,11,3,INK)
			block.call(14,10,21,13,HAIR)
			block.call(17,7,15,18,HAIR)
			block.call(18,8,9,2,"46638a")
			if not side:
				block.call(18,14,16,9,SKIN)
				block.call(20,22,12,3,SKIN)
				block.call(17,12,5,5,HAIR)
				block.call(23,12,4,3,HAIR)
				for eye in [23,30]:
					block.call(eye,17,2,1 if pose==8 else 4,INK)
				block.call(26,22,3,2 if pose==11 else 1,"b05a56")
			# Studio headphones with a short boom microphone
			block.call(12,10,2,10,INK)
			block.call(14,7,2,5,TEAL)
			block.call(16,5,17,2,TEAL)
			block.call(33,7,2,4,TEAL)
			block.call(10,14,8,10,INK)
			block.call(11,15,6,8,TEAL)
			block.call(12,16,3,5,LIGHT)
			block.call(35,14,3,9,INK)
			block.call(35,15,2,6,TEAL)
			if not side:
				block.call(16,22,5,1,INK)
				block.call(20,21,3,2,INK)
			if pose in [3,4,6,12]:
				block.call(23,28,16,9,INK)
				block.call(24,29,14,6,HAIR)
				block.call(29,31,4,2,LIGHT)
				block.call(20,36,19,1,"b7c9ff")
			if pose==10:
				block.call(30,25,6,6,"fff1cf")
		atlas = ImageTexture.create_from_image(sheet)
	return atlas
