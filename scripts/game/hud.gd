## The heads-up display: health, stamina, the quest log, toasts and the dialogue box.
##
## Built in code rather than as a `.tscn` so the whole layout is reviewable in one file and
## there is no scene-vs-script split to drift. Every value it shows comes from `set_state`,
## which `game.gd` calls once a frame; the HUD adds no rules of its own.
extends CanvasLayer

const BAR_WIDTH: int = 260
const BAR_HEIGHT: int = 14

var _health_fill: ColorRect = null
var _stamina_fill: ColorRect = null
var _health_label: Label = null
var _quest_label: Label = null
var _bag_label: Label = null
var _toast_label: Label = null
var _dialogue_panel: PanelContainer = null
var _dialogue_speaker: Label = null
var _dialogue_text: Label = null
var _stats_label: Label = null


func _ready() -> void:
	var root := Control.new()
	root.set_anchors_preset(Control.PRESET_FULL_RECT)
	root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(root)

	# Health and stamina, top left.
	var bars := VBoxContainer.new()
	bars.position = Vector2(20, 18)
	bars.add_theme_constant_override("separation", 6)
	root.add_child(bars)

	_health_label = _make_label("HP", 14)
	bars.add_child(_health_label)
	_health_fill = _make_bar(bars, Color(0.72, 0.24, 0.32))
	_stamina_fill = _make_bar(bars, Color(0.32, 0.62, 0.72))

	# Quest log, top right.
	_quest_label = _make_label("", 14)
	_quest_label.set_anchors_preset(Control.PRESET_TOP_RIGHT)
	_quest_label.position = Vector2(-360, 18)
	_quest_label.size = Vector2(340, 220)
	_quest_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	root.add_child(_quest_label)

	# What the player is carrying. The shards are the only reason `v02_shards` can finish,
	# and a pickup that leaves no trace on screen is indistinguishable from one that failed.
	_bag_label = _make_label("", 13)
	_bag_label.set_anchors_preset(Control.PRESET_TOP_RIGHT)
	_bag_label.position = Vector2(-360, 244)
	_bag_label.size = Vector2(340, 120)
	_bag_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	_bag_label.add_theme_color_override("font_color", Color(0.78, 0.86, 0.78))
	root.add_child(_bag_label)

	# Toast, bottom centre.
	_toast_label = _make_label("", 20)
	_toast_label.set_anchors_preset(Control.PRESET_CENTER_BOTTOM)
	_toast_label.position = Vector2(-320, -110)
	_toast_label.size = Vector2(640, 40)
	_toast_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	root.add_child(_toast_label)

	# Dialogue box, above the toast.
	_dialogue_panel = PanelContainer.new()
	_dialogue_panel.set_anchors_preset(Control.PRESET_CENTER_BOTTOM)
	_dialogue_panel.position = Vector2(-380, -420)
	_dialogue_panel.size = Vector2(760, 200)
	var style := StyleBoxFlat.new()
	style.bg_color = Color(0.04, 0.05, 0.08, 0.92)
	style.border_color = Color(0.55, 0.48, 0.75, 0.9)
	style.set_border_width_all(2)
	style.set_corner_radius_all(6)
	_dialogue_panel.add_theme_stylebox_override("panel", style)
	root.add_child(_dialogue_panel)

	var inner := VBoxContainer.new()
	inner.add_theme_constant_override("separation", 8)
	_dialogue_panel.add_child(inner)
	_dialogue_speaker = _make_label("", 18)
	_dialogue_speaker.add_theme_color_override("font_color", Color(0.95, 0.82, 0.45))
	inner.add_child(_dialogue_speaker)
	_dialogue_text = _make_label("", 15)
	_dialogue_text.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	inner.add_child(_dialogue_text)
	_dialogue_panel.visible = false

	# Frame rate, bottom right. Cheap, and the only way to see a stutter without a profiler.
	_stats_label = _make_label("", 12)
	_stats_label.set_anchors_preset(Control.PRESET_BOTTOM_RIGHT)
	_stats_label.position = Vector2(-140, -34)
	_stats_label.size = Vector2(120, 24)
	_stats_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	root.add_child(_stats_label)


func _make_label(text: String, size: int) -> Label:
	var label := Label.new()
	label.text = text
	label.add_theme_font_size_override("font_size", size)
	label.add_theme_color_override("font_color", Color(0.92, 0.94, 0.96))
	label.add_theme_color_override("font_shadow_color", Color(0, 0, 0, 0.8))
	label.add_theme_constant_override("shadow_offset_x", 1)
	label.add_theme_constant_override("shadow_offset_y", 1)
	label.mouse_filter = Control.MOUSE_FILTER_IGNORE
	return label


func _make_bar(parent: Node, color: Color) -> ColorRect:
	var back := ColorRect.new()
	back.color = Color(0.08, 0.09, 0.12, 0.9)
	back.custom_minimum_size = Vector2(BAR_WIDTH, BAR_HEIGHT)
	parent.add_child(back)
	var fill := ColorRect.new()
	fill.color = color
	fill.position = Vector2(1, 1)
	fill.size = Vector2(BAR_WIDTH - 2, BAR_HEIGHT - 2)
	back.add_child(fill)
	return fill


## Called once per frame by `game.gd`. Everything the HUD knows arrives here.
func set_state(
		health: int,
		max_health: int,
		stamina: int,
		max_stamina: int,
		quest_text: String,
		toast: String,
		speaker: String,
		dialogue: String,
		fps: int,
		bag_text: String = ""
) -> void:
	_bag_label.text = bag_text
	_health_label.text = "HP %d / %d" % [health, max_health]
	var health_ratio: float = 0.0
	if max_health > 0:
		health_ratio = clampf(float(health) / float(max_health), 0.0, 1.0)
	_health_fill.size = Vector2((BAR_WIDTH - 2) * health_ratio, BAR_HEIGHT - 2)
	var stamina_ratio: float = 0.0
	if max_stamina > 0:
		stamina_ratio = clampf(float(stamina) / float(max_stamina), 0.0, 1.0)
	_stamina_fill.size = Vector2((BAR_WIDTH - 2) * stamina_ratio, BAR_HEIGHT - 2)

	_quest_label.text = quest_text
	_toast_label.text = toast
	_stats_label.text = "%d fps" % fps

	var open: bool = dialogue != ""
	_dialogue_panel.visible = open
	if open:
		_dialogue_speaker.text = speaker
		_dialogue_text.text = dialogue
