extends "res://tests/pacchetto_livello.gd"
# (23/12/2026) Fotografa il bunker di Patus (la stanza unica del 23/12, scripts/bunker_art.gd) e la sua discesa per l'Editor
# livelli KAIMAN. Sta fuori dal gioco apposta: il gioco si legge soltanto, non si aggiunge niente alla sua cartella.
# Lo lancia crea_pacchetto_bunker.py; a mano (APPDATA su una cartella di prova!):
#   Godot --path <gioco> --resolution 1152x648 <questa cartella>/esporta_bunker.tscn -- <uscita>
# Scene: bunker (la striscia con cabina, cancello, addestratore e capo scienziato), discesa (terreno, edificio e striscia).

const BkArt := preload("res://scripts/bunker_art.gd")

func _run() -> void:
	await get_tree().process_frame
	if not BkArt.ok():
		print("ERRORE: nel gioco il bunker nuovo e' spento o mancano i disegni (bunker_art.gd)")
		get_tree().quit(1)
		return
	KaimanSplash.shown_at_launch = true
	P.admin_jump = true
	P.finale_resume = "pad"
	P.reset_parts(false)
	P.player_name = "Prova"
	var planet: Node = load("res://scenes/planet.tscn").instantiate()
	get_tree().root.add_child(planet)
	planet.OptionsScript.immortal = true
	var f = null
	var ok := false
	for i in 900:          # finche' l'atterraggio e' finito e si puo' camminare: prima la scena si costruisce ancora
		await _wait(0.05)
		if planet.dlg_active:
			planet._advance_dialog()
		f = planet.get("finale")
		if f != null and f.hero != null and is_instance_valid(f.hero) and f.controlling and not f.busy and not planet.dlg_active:
			ok = true
			break
	if not ok:
		print("ERRORE: la pista di Patus non e' partita")
		get_tree().quit(1)
		return
	await _wait(1.0)
	f.set_process(false)
	# il bunker della seconda visita: c'e' anche il capo scienziato. Cancello aperto, si vede la cabina
	f.bunker_final = true
	f._bk_build(0, 0, false)
	await _wait(0.6)
	await _dump(f, "bunker")
	# la discesa: i pezzi del mondo di BkArt.Ride alla loro posizione vera, con la cabina a meta' strada
	f._reset()
	for i in 3:
		await get_tree().process_frame          # i nodi di prima se ne vanno davvero solo a fine fotogramma
	f.floor_y = 580.0
	var sv = BkArt.Ride.new()
	sv.Art = BkArt
	f.root.add_child(sv)
	sv.set_process(false)
	sv.t = 4.2
	sv._place()
	for c in sv.world.get_children():
		sv.world.remove_child(c)
		f.root.add_child(c)
	await _dump(f, "discesa")
	print("FATTO ", out)
	get_tree().quit(0)

# il buio della discesa (BkArt.Dark) dice da solo quanto e' grande
func _bounds(n: Node, acc: Array) -> void:
	if n is BkArt.Dark:
		var r := Rect2(n.x.x, n.y0, n.x.y - n.x.x, n.y1 - n.y0)
		acc[0] = r if not acc[1] else (acc[0] as Rect2).merge(r)
		acc[1] = true
		return
	super(n, acc)
