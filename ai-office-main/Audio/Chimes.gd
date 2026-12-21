extends Node

# A short attack and a decaying second harmonic give the office cues a soft bell tone.
const RATE := 24000
const CUES := {
	"open": [784, 988],
	"start": [523, 659, 784],
	"handoff": [880, 1175],
	"coffee": [1319, 1568],
	"meeting": [523, 659, 784, 1047],
	"failed": [392, 294],
	"typing": [130, 185, 142],
}
var sounds := {}
var muted := false
var rng := RandomNumberGenerator.new()

func _ready() -> void:
	var settings := ConfigFile.new()
	if settings.load("user://sound.cfg") == OK:
		muted = settings.get_value("audio","muted",false)
	if DisplayServer.get_name() == "headless":
		return
	rng.seed = 427
	for key in CUES:
		var player := AudioStreamPlayer.new()
		player.stream = synth(CUES[key],key=="typing")
		player.volume_db = -14 if key=="typing" else -9
		add_child(player)
		sounds[key] = player

func synth(notes: Array, keys: bool) -> AudioStreamWAV:
	var sound := AudioStreamWAV.new()
	sound.format = AudioStreamWAV.FORMAT_16_BITS
	sound.mix_rate = RATE
	var data := PackedByteArray()
	var interval := 0.085 if keys else 0.1
	var length := int(RATE*(interval*notes.size()+0.32))
	data.resize(length*2)
	for sample in length:
		var value := 0.0
		for i in notes.size():
			var t := float(sample)/RATE - i*interval
			if t < 0 or t > 0.4:
				continue
			var angle: float = TAU*notes[i]*t
			if keys:
				value += (rng.randf_range(-0.3,0.3)+sin(angle)*0.45)*exp(-145*t)
			else:
				value += (sin(angle)+0.25*sin(angle*2.01))*minf(t*180,1)*exp(-14*t)
		data.encode_s16(sample*2,clampi(int(value*11800),-32768,32767))
	sound.data = data
	return sound

func play(key: String) -> void:
	if not muted and sounds.has(key):
		sounds[key].play()

func toggle() -> void:
	muted = not muted
	if muted:
		for sound in sounds.values():
			sound.stop()
	else:
		play("open")
	var settings := ConfigFile.new()
	settings.set_value("audio","muted",muted)
	settings.save("user://sound.cfg")

func _exit_tree() -> void:
	for sound in sounds.values():
		if is_instance_valid(sound):
			sound.stop()
			sound.stream = null
	sounds.clear()
