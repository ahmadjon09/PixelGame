## AETHERFALL main scene controller.
##
## Phase 0 scope: prove the project opens, runs and reacts to input actions.
## Deliberately tiny - player movement arrives in Phase 1 as its own scene.
extends Node2D

## Project title used by the on-screen boot label.
@export var title_text: String = "AETHERFALL"

## Runtime status shown under the title; replaced by real state in later phases.
@export var status_text: String = "Phase 0 - harness online"

var _ticks: int = 0

@onready var _title_label: Label = $UI/TitleLabel
@onready var _status_label: Label = $UI/StatusLabel
@onready var _beacon: Polygon2D = $World/Beacon


func _ready() -> void:
	_title_label.text = title_text
	_status_label.text = status_text
	print("[main] ready - AETHERFALL %s" % title_text)


func _physics_process(delta: float) -> void:
	_ticks += 1
	# A gentle pulse so a human can tell the scene is alive at a glance.
	var pulse: float = 0.9 + 0.1 * sin(float(_ticks) * delta * 3.0)
	_beacon.scale = Vector2(pulse, pulse)


func _unhandled_input(event: InputEvent) -> void:
	if not event.is_action_pressed("interact"):
		return
	_status_label.text = "input action 'interact' received"
	print("[main] interact action received at tick %d" % _ticks)
