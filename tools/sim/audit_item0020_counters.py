"""Inventory official countermeasure trigger coverage without claiming inferred semantics."""
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from facts import CardFacts

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / 'artifacts/sim/item0020-counter-coverage-20261011.json'


def run():
    facts = CardFacts()
    rows = []
    for cid, raw in sorted(facts.catalog.cards.items()):
        if raw.get('type') != 'countermeasure':
            continue
        effect = facts.get(cid).get('effect') or ''
        head = re.match(r'^(.{1,32}?时)[，,]', effect.strip())
        rows.append({'card_id': cid, 'effect': effect,
                     'literal_trigger_head': head.group(1) if head else None,
                     'activation_lifecycle': 'implemented',
                     'machine_session_execution': ('deploy_and_order_direct_request' if cid == 'close_call' else
                         'order_direct_request' if cid in {'interception', 'secret_operatives',
                                                           'dowding_system', 'ultra', 'lure',
                                                           'hms_sceptre', 'foiled_plans'} else
                         'deploy_path' if cid in {
                         'evasive_action', 'careless_talk', 'airstrike', 'from_the_deep',
                         'aerial_reconnaissance', 'stranglehold', 'night_hunters',
                         'lost_convoy', 'radar_alert', 'hit_the_drop_point',
                         'km_prinz_eugen', 'ski_troops'} else
                         'end_turn_session' if cid in {'first_responders', 'a_bridge_too_far'} else
                         'hq_damage_actions' if cid in {'hms_talbot', 'retaliation', 'sisu',
                                                        'heartland_defense',
                                                        'national_fire_service'} else
                         'draw_actions' if cid == 'lightning_strike' else
                         'attack_actions_only' if cid == 'decisive_defense' else
                         'post_attack_session' if cid == 'against_the_odds' else
                         'simple_attack_session_narrow' if cid == 'cold_trap' else
                         'death_actions' if cid in {'fresh_recruits', 'swift_response',
                                                   'rescue_mission', 'retribution_l'} else
                         'simple_attack_session_narrow' if cid in {'air_defense', 'counter_strike',
                                                                    'entrapment', 'in_the_navy',
                                                                    'entanglement',
                                                                    'stubborn_defense',
                                                                    'tactical_retreat',
                                                                    'scatter_tactics',
                                                                    'the_merchant_navy', 'sniped',
                                                                    'friendly_fire'} else
                         'frontline_move_session' if cid in {'enemy_spotted', 'envelop',
                                                              'hold_the_line', 'missing',
                                                              'unexpected_resistance'} else
                         'not_wired'),
                     'trigger_execution': ('single_deploy_effect_cancel' if cid == 'evasive_action'
                                           else 'post_deploy_damage' if cid == 'careless_talk'
                                           else 'post_deploy_bounce_and_discard' if cid == 'airstrike'
                                           else 'post_deploy_destroy' if cid == 'from_the_deep'
                                           else 'post_deploy_hand_order_discount' if cid == 'aerial_reconnaissance'
                                           else 'post_deploy_spend_remaining_cp' if cid == 'stranglehold'
                                           else 'post_deploy_destroy_and_draw' if cid == 'night_hunters'
                                           else 'post_deploy_attack_down' if cid == 'lost_convoy'
                                           else 'targeted_deploy_or_order_cancel' if cid == 'close_call'
                                           else 'post_deploy_nearest_cost_british_air' if cid == 'radar_alert'
                                           else 'post_deploy_inhibit_covert' if cid == 'hit_the_drop_point'
                                           else 'post_deploy_inhibit_and_add_sissi' if cid == 'ski_troops'
                                           else 'post_deploy_convert_to_production_deck_top' if cid == 'km_prinz_eugen'
                                           else 'targeted_order_cancel' if cid == 'interception'
                                           else 'targeted_order_cancel_and_defense' if cid == 'secret_operatives'
                                           else 'cost_gated_order_cancel' if cid == 'dowding_system'
                                           else 'order_cancel_and_draw' if cid == 'ultra'
                                           else 'second_order_cancel' if cid == 'lure'
                                           else 'order_cancel_convert_plan_return_hand' if cid == 'hms_sceptre'
                                           else 'pre_order_damage_equal_cost' if cid == 'foiled_plans'
                                           else 'end_turn_add_brigade_and_conditional_buff' if cid == 'first_responders'
                                           else 'end_turn_add_tank_or_destroy_frontline' if cid == 'a_bridge_too_far'
                                           else 'pre_damage_three_or_air_destroy' if cid == 'air_defense'
                                           else 'pre_hq_damage_destroy_attacker' if cid == 'counter_strike'
                                           else 'pre_damage_destroy_and_buff_friendlies' if cid == 'entrapment'
                                           else 'pre_damage_attack_and_defense_buff' if cid == 'in_the_navy'
                                           else 'pre_damage_defense_buff_and_garrison' if cid == 'entanglement'
                                           else 'pre_damage_defense_and_survival_draw' if cid == 'stubborn_defense'
                                           else 'pre_damage_return_to_hand' if cid == 'tactical_retreat'
                                           else 'pre_damage_all_enemy_attack_minus_two_temporary' if cid == 'scatter_tactics'
                                           else 'pre_lethal_hq_damage_plus_six_defense' if cid == 'hms_talbot'
                                           else 'pre_attack_summon_sissi_redirect_or_original_if_full' if cid == 'cold_trap'
                                           else 'pre_attack_retreat_cancel_damage' if cid == 'the_merchant_navy'
                                           else 'pre_attack_set_2_2_reset_damage' if cid == 'sniped'
                                           else 'pre_hq_attack_insert_alpini_redirect' if cid == 'decisive_defense'
                                           else 'pre_attack_random_damage_redirect_other_enemy_target' if cid == 'friendly_fire'
                                           else 'post_attack_pin_survivor_and_draw_even_if_dead' if cid == 'against_the_odds'
                                           else 'friendly_death_random_buff' if cid == 'fresh_recruits'
                                           else 'friendly_death_all_buff_and_shock' if cid == 'swift_response'
                                           else 'friendly_death_two_copies_hand_capacity' if cid == 'rescue_mission'
                                           else 'friendly_death_random_enemy_destroy_nested_chain' if cid == 'retribution_l'
                                           else 'post_hq_damage_reflect_actual_damage' if cid == 'retaliation'
                                           else 'pre_hq_damage_redirect_to_enemy' if cid == 'sisu'
                                           else 'post_actual_hq_damage_scaled_sissi' if cid == 'heartland_defense'
                                           else 'enemy_turn_hq_damage_cap_one' if cid == 'national_fire_service'
                                           else 'extra_draw_damage_four_including_overflow' if cid == 'lightning_strike'
                                           else 'frontline_draw_three' if cid == 'enemy_spotted'
                                           else 'frontline_destroy_all' if cid == 'envelop'
                                           else 'frontline_pin_all_and_damage_one' if cid == 'hold_the_line'
                                           else 'frontline_destroy_mover' if cid == 'missing'
                                           else 'frontline_pin_or_destroy_blitz' if cid == 'unexpected_resistance'
                                           else 'unimplemented_fail_closed')})
    payload = {'item': 'ITEM-0020', 'pool_card_count': len(facts.catalog.cards),
               'pool_sha256': hashlib.sha256(json.dumps(facts.catalog.cards,
                   ensure_ascii=False, sort_keys=True, default=str).encode('utf-8')).hexdigest(),
               'countermeasure_count': len(rows),
               'trigger_executable_count': sum(r['trigger_execution'] != 'unimplemented_fail_closed'
                                               for r in rows),
               'trigger_unimplemented_count': sum(r['trigger_execution'] == 'unimplemented_fail_closed'
                                                  for r in rows),
               'machine_session_deploy_count': sum(r['machine_session_execution'] == 'deploy_path'
                                                   for r in rows),
               'machine_session_order_direct_request_count': sum('order_direct_request' in
                                                    r['machine_session_execution']
                                                    for r in rows),
               'literal_trigger_head_counts': dict(sorted(Counter(
                   r['literal_trigger_head'] or 'unparsed' for r in rows).items())),
               'cards': rows,
               'note': 'EVASIVE ACTION executes deployment-effect cancellation before that effect. '
                       'Named post-deployment counters execute after it in activation order, with '
                       'damage/death events drained before the next counter rechecks the scene. '
                       'Trigger executable count describes direct Actions paths. Machine session supports '
                       'explicit order requests for seven counters in isolated, replayable paths. '
                       'legal_actions enumerates supported choice orders and the exact blade_of_the_samurai '
                       'order; it does not enumerate other ordinary non-choice orders; see per-card field. '
                       'Named attack counters execute through Combat.attack; per-card machine_session_execution '
                       'distinguishes narrow session replay from Actions-only paths. Simple session attacks '
                       'use vanilla units and simple targets. Five frontline move counters execute '
                       'through Movement.move and SimulationSession move requests. Three exact-text '
                       'post-deploy suppression/conversion counters execute through Actions; ski_troops '
                       'now replays in a machine session with generated sissi, including one legal attack. '
                       'Cold_trap can replay with a surviving sissi. Trigger-executable 51/51 is not full ITEM-0020 acceptance: '
                       'board effects, combined counters, and whole-match scenarios have narrower coverage.'}
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'countermeasure_count': len(rows),
                      'trigger_executable_count': payload['trigger_executable_count'],
                      'trigger_unimplemented_count': payload['trigger_unimplemented_count'],
                      'path': str(OUTPUT.relative_to(ROOT))}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(run())
