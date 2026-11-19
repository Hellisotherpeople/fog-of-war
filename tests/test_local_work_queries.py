"""Nearby work must preserve capture rules and the surgeon's patient priority/tie order."""
from copy import deepcopy
from unittest.mock import patch

from scene import command_field, objective, soldier
from fow import ai, commander
from fow.body import Wound


def test_capture_query_matches_full_roster_after_movement_and_casualties():
    g = command_field()
    o = objective(g, 30, 25)
    casualty = soldier(g, 31, 25)
    soldier(g, 36, 25)
    soldier(g, 37, 25, nation='germany')
    leaver = soldier(g, 34, 29, nation='germany')
    g.actor_array()
    # Change position and eligibility after the spatial index already exists.
    leaver.x, leaver.y = 55, 25
    g.note_move(leaver)
    casualty.body.dead = True
    reference = deepcopy(g)
    with patch.object(reference, 'near', return_value=reference.actors):
        commander.update_objectives(reference, 5)
    commander.update_objectives(g, 5)
    assert [(ob.owner, ob.contested, ob.hold_time) for ob in g.map.objectives] == [
        (ob.owner, ob.contested, ob.hold_time) for ob in reference.map.objectives]
    assert o.hold_time == 5 and not o.contested


def test_surgeon_preserves_priority_and_original_roster_tie_breaking():
    g = command_field()
    surgeon = g.player
    first = soldier(g,11,10)
    tied = soldier(g,10,11)
    distant = soldier(g,60,10)
    for patient,bleed in ((first,3),(tied,3),(distant,20)):
        patient.body.wounds.append(Wound('l_arm',bleed,'bullet'))
    with patch('fow.medical.at_aid_post',return_value=True), \
         patch('fow.medical.can_help',return_value=True), \
         patch('fow.medical.needs_surgery',return_value=False), \
         patch('fow.medical.first_aid',side_effect=lambda game,who,patient:patient.id):
        with patch.object(g,'near',return_value=g.actors):
            reference = ai.surgeon_act(g,surgeon,[])
        assert ai.surgeon_act(g,surgeon,[]) == reference == first.id
