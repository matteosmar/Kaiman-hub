extends "res://tests/pacchetto_livello.gd"
# (24/12/2026) Fotografa la superficie di Patus (mare e spiaggia oltre il cancello) per l'Editor livelli KAIMAN, com'e' oggi:
# base dell'Unione, palme A e B, citofoni, cancello a tre lastre. Sta fuori dal gioco apposta: il gioco si legge soltanto.
# Lo lancia crea_pacchetti_patus.py; a mano (APPDATA su una cartella di prova!):
#   Godot --path <gioco> --resolution 1152x648 <questa cartella>/esporta_superficie.tscn -- <uscita>

func _run() -> void:
	await get_tree().process_frame
	KaimanSplash.shown_at_launch = true
	P.admin_jump = true
	P.finale_resume = "patus"
	P.reset_parts(false)
	P.player_name = "Prova"
	var planet: Node = load("res://scenes/planet.tscn").instantiate()
	get_tree().root.add_child(planet)
	planet.OptionsScript.immortal = true
	var f = null
	var ok := false
	for i in 900:
		await _wait(0.05)
		if planet.dlg_active:
			planet._advance_dialog()
		f = planet.get("finale")
		if f != null and f.sea != null and is_instance_valid(f.sea) and f.controlling and not f.busy and not planet.dlg_active:
			ok = true
			break
	if not ok:
		print("ERRORE: il mare di Patus non e' partito")
		get_tree().quit(1)
		return
	f.tide_t = 0.0          # bassa marea ferma: palme aperte, piante chiuse, cancello chiuso
	await _wait(2.5)
	f.tide_t = 0.0
	await _wait(0.2)
	f.set_process(false)
	await _dump(f, "superficie")
	print("FATTO ", out)
	get_tree().quit(0)
