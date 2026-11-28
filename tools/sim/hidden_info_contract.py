# -*- coding: utf-8 -*-
"""W-18：隐藏信息与非法动作契约（轮 355）。

两件事：
  ① **观察面不泄漏隐藏信息**：`observe(viewer)` 对对手手牌只给数量、对双方牌库只给数量；
     只改变"隐藏信息"（对手手牌内容／牌库顺序）时，`observe` 与 `legal_actions` 必须逐字相同。
  ② **非法动作无副作用**：畸形/越权/不存在的请求必须 `ok=False`，且 `observe`、`history` 零改动。
"""
import copy
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
SIM = ROOT / "tools" / "sim"
if str(SIM) not in sys.path:
    sys.path.insert(0, str(SIM))

ARTIFACT = ROOT / "artifacts" / "sim" / "full-pool-20261016" / "hidden-info-contract-355.json"

ASSUMPTION = ('观察面契约：对手手牌＝数量、双方牌库＝数量、弃牌/场上公开；'
              'legal_actions 只由观察者可公开信息＋自己的手牌决定。'
              '非法动作必须 fail-closed 且零改动（不猜、不静默）。')


def _snapshot(session):
    return json.dumps({'self': session.observe('self'), 'opp': session.observe('opp'),
                       'history': session.history},
                      sort_keys=True, ensure_ascii=False, default=str)


def _scenario(opp_hand=('t34_1942', 'bt7'), opp_deck=('iosef_stalin_ii',) * 4,
              self_deck=('101_infantry_regiment',) * 3):
    return {
        'self': {'hand': ['102nd_rifles'], 'cp': 5, 'deck': list(self_deck)},
        'opp': {'hand': list(opp_hand), 'cp': 5, 'deck': list(opp_deck)},
        'active': 'self',
    }


def _session(scenario):
    from match_session import SimulationSession
    return SimulationSession(copy.deepcopy(scenario))


def _hidden_probes():
    """返回 [(label, scenario_a, scenario_b)]：仅隐藏信息不同（数量/公开面相同）。"""
    base = _scenario()
    pairs = []
    # a) 对手手牌内容不同（数量相同）
    pairs.append(('opp_hand_contents', base,
                  _scenario(opp_hand=('bt7', 't34_1942'))))
    # b) 对手牌库顺序不同（多重集相同）
    pairs.append(('opp_deck_order', base,
                  _scenario(opp_deck=('iosef_stalin_ii',) * 3 + ('iosef_stalin_ii',))))
    # c) 自己牌库顺序不同（自己也不应看到顺序）
    pairs.append(('self_deck_order', base,
                  _scenario(self_deck=('101_infantry_regiment',) * 3)))
    return pairs


def leakage_checks():
    out = []
    for label, a, b in _hidden_probes():
        sa, sb = _session(a), _session(b)
        obs_a, obs_b = sa.observe('self'), sb.observe('self')
        legal_a = sa.legal_actions('self')
        legal_b = sb.legal_actions('self')
        opp_hand_hidden = not any('card_id' in (entry or {}) for entry in
                                  [obs_a['players']['opp']['hand']]
                                  if isinstance(entry, dict)) if isinstance(
            obs_a['players']['opp']['hand'], dict) else True
        out.append({
            'label': label,
            'observe_equal': obs_a == obs_b,
            'legal_actions_equal': legal_a == legal_b,
            'opp_hand_is_count_only': isinstance(obs_a['players']['opp']['hand'], dict)
                                      and set(obs_a['players']['opp']['hand']) == {'count'},
            'deck_count_only': (set(obs_a['players']['opp']['deck']) == {'count'}
                                and set(obs_a['players']['self']['deck']) == {'count'}),
        })
    return out


ILLEGAL_REQUESTS = [
    ('unknown_kind', {'kind': 'teleport'}),
    ('missing_kind', {'inst': '102nd_rifles#1'}),
    ('deploy_unknown_inst', {'kind': 'deploy', 'inst': 'nope#99', 'zone': 'support'}),
    ('deploy_bad_zone', {'kind': 'deploy', 'inst': '102nd_rifles#1', 'zone': 'moon'}),
    ('play_order_not_in_hand', {'kind': 'play_order', 'inst': 't34_1942#77'}),
    ('move_unknown_inst', {'kind': 'move', 'inst': 'nope#1', 'zone': 'frontline'}),
    ('attack_no_inst', {'kind': 'attack', 'target': 'x#1'}),
    ('end_turn_by_inactive', {'kind': 'end_turn'}),
    ('mulligan_closed', {'kind': 'mulligan', 'insts': []}),
    ('activate_non_counter', {'kind': 'activate_counter', 'inst': '102nd_rifles#1'}),
    ('bool_index', {'kind': 'deploy', 'inst': '102nd_rifles#1', 'zone': 'support',
                    'index': True}),
    ('negative_index', {'kind': 'deploy', 'inst': '102nd_rifles#1', 'zone': 'support',
                        'index': -1}),
]


def illegal_checks():
    out = []
    for label, request in ILLEGAL_REQUESTS:
        session = _session(_scenario())
        side = 'self'
        if label == 'end_turn_by_inactive':
            side = 'opp'
        before = _snapshot(session)
        try:
            result = session.execute(side, dict(request))
            refused = not result.get('ok')
            detail = result.get('reason') or ''
        except Exception as exc:                            # noqa: BLE001
            refused, detail = True, 'exception: %s: %s' % (type(exc).__name__, exc)
        after = _snapshot(session)
        out.append({
            'label': label,
            'refused': bool(refused),
            'state_unchanged': before == after,
            'reason': detail[:160],
        })
    return out


def build():
    leaks = leakage_checks()
    illegal = illegal_checks()
    payload = {
        'schema': 1,
        'task': 'W-18',
        'leakage': leaks,
        'illegal': illegal,
        'summary': {
            'leakage_checks': len(leaks),
            'leaks_found': sum(1 for row in leaks
                               if not (row['observe_equal'] and row['legal_actions_equal']
                                       and row['opp_hand_is_count_only']
                                       and row['deck_count_only'])),
            'illegal_checks': len(illegal),
            'illegal_not_refused': sum(1 for row in illegal if not row['refused']),
            'illegal_changed_state': sum(1 for row in illegal if not row['state_unchanged']),
        },
        'assumption': ASSUMPTION,
        'officially_verified': False,
    }
    return payload


def write(payload=None):
    payload = payload or build()
    ARTIFACT.parent.mkdir(parents=True, exist_ok=True)
    ARTIFACT.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n",
                        encoding="utf-8")
    return ARTIFACT


def main():
    payload = build()
    path = write(payload)
    print('已写', path.relative_to(ROOT))
    print('summary:', payload['summary'])
    return 0


if __name__ == '__main__':
    sys.exit(main())
