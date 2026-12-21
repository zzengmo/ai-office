extends SceneTree

const UI = preload("res://Panels/Kit.gd")

func _initialize() -> void:
	run.call_deferred()

func run() -> void:
	var office = preload("res://Office.tscn").instantiate()
	root.add_child(office)
	var api = office.api
	api.mode = 0
	await process_frame
	await process_frame
	office.prompt.grab_focus()
	office.prompt.text = "대학생 면접 연습"
	office.open_sheet("test","입력 확인")
	var budget := UI.numeric(office.content,"예산","원")
	for pair in [["0","0"],["001000","1,000"],["1000000","1,000,000"],["12345원","12,345"]]:
		budget.text = pair[0]
		budget.caret_column = budget.text.length()
		UI.format_input(budget.text,budget,"원")
		assert(budget.text == pair[1])
		assert(UI.number(budget) == pair[1].replace(",",""))
	for invalid in ["-1","1.2","+2","1,00","10만","9999999999999999"]:
		budget.text = invalid
		assert(UI.number(budget) == "invalid")
	office.close_sheet()
	assert(office.prompt.has_focus())
	assert(office.prompt.text == "대학생 면접 연습")
	var demo = api.demo
	var project := {"project_id":"test","selected_idea":"면접 연습","customer":"취업 준비생","budget":1000000,
		"results":{},"events":[],"tasks":[],"models":{},"prompt":"면접 연습"}
	for i in 5:
		demo.task(project,demo.KEYS[i],"completed","완료")
		demo.make_result(project,i)
	api.results = project.results
	api.status = "completed"
	api.id = "test"
	office.refresh()
	office.open_dashboard()
	await process_frame
	var tabs = office.content.get_child(0)
	assert(tabs.get_tab_count() == 6)
	for tab in tabs.get_tab_count():
		tabs.current_tab = tab
		await process_frame
	office.close_sheet()
	office.open_report()
	await process_frame
	office.close_sheet()
	office.world.clear()
	office.follow_button.button_pressed = true
	office.world.people[1].set_work("running",true)
	office.track_work(0.2)
	assert(office.world.zoom > 1)
	office.home()
	assert(office.world.zoom == 1)
	print("PASS OfficeSmoke")
	quit()
