extends SceneTree

func _initialize() -> void:
	verify.call_deferred()

func check(condition: bool, message: String) -> bool:
	if condition:
		return true
	push_error(message)
	quit(1)
	return false

func verify() -> void:
	var expected := ""
	var manual_open := false
	var expected_data := ""
	for arg in OS.get_cmdline_user_args():
		if arg.begins_with("--expect-shop="):
			expected = arg.trim_prefix("--expect-shop=")
		elif arg == "--select-shop":
			manual_open = true
		elif arg.begins_with("--isolated-data="):
			expected_data = arg.trim_prefix("--isolated-data=").replace("\\","/").to_lower()
	if not check(not expected.is_empty(), "expected project ID is required"):
		return
	if not check(not expected_data.is_empty() and OS.get_user_data_dir().replace("\\","/").to_lower().begins_with(expected_data), "user data is not isolated"):
		return
	var office = preload("res://Office.tscn").instantiate()
	root.add_child(office)
	var end := Time.get_ticks_msec() + 18000
	while Time.get_ticks_msec() < end and (office.api.id.is_empty() or office.api.updated.is_empty()):
		await create_timer(0.06).timeout
	if manual_open:
		await office.api.restore({"project_id":expected,"selected_idea":"운영 복원 테스트","status":"awaiting_confirmation"})
	if not check(office.api.id == expected, "the latest explicitly opened project was not restored"):
		return
	if not check(office.api.base_url.ends_with("/live"), "LIVE connection was not restored"):
		return
	if not check(office.page == "today", "today's tasks did not open on restore"):
		return
	if not check(office.api.agenda.get("counts",{}).get("awaiting_confirmation",0)==1, "order check did not load"):
		return
	if not check(office.api.agenda.get("counts",{}).get("sold_out",0)>0, "stock check did not load"):
		return
	print("PASS AgendaSmoke ", "saved manual selection" if manual_open else "restored after restart")
	quit()
