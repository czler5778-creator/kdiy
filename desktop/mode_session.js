/*!
 * mode_session.js — KDIY 统一会话组件（UI-02 / CARD-0082）
 *
 * 唯一入口：ModeSession.renderSession({ mode, payload }) → 渲染到 #right
 * 段数约定：cards / single / diy = 6 段固定标题；deck = 7 段（前 6 段同模板 + 第 7 段「改进建议」）
 * 每段必带「依据：」行；无证据时该行写「依据：未知」。
 * DIY 复用同一组件（同一 6 段模板），不另起渲染分支。
 *
 * CARD-0097 / SESSION-02：右栏接真实卡 —— 卡字段一律「按 id 查 data/cards-index.json」
 * （CARD_INDEX_URL；可用 setCardsIndex 注入，浏览器下懒加载）。查不到就写「未知」，
 * 不使用任何样例卡/假数据兜底。依据行会写明 data/cards-index.json#<id> 便于复核。
 */
(function (root, factory) {
  var api = factory();
  if (typeof module !== 'undefined' && module.exports) { module.exports = api; }
  if (root) { root.ModeSession = api; }
  if (typeof process !== 'undefined' && process.argv && process.argv.indexOf('--selftest') >= 0) {
    var failed = api.selftest();
    if (typeof process.exit === 'function') { process.exit(failed ? 1 : 0); }
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  var BASE_TITLES = ['当前对象', '关键数据', '规则与关键词', '校验结果', '已知缺口', '下一步'];
  var DECK_TITLE = '改进建议';
  var MODES = ['cards', 'single', 'deck', 'diy'];
  var UNKNOWN = '未知';

  function str(v) {
    if (v === null || v === undefined) { return ''; }
    if (typeof v === 'string') { return v.trim(); }
    if (typeof v === 'number' || typeof v === 'boolean') { return String(v); }
    if (Array.isArray(v)) { return v.map(str).filter(Boolean).join('、'); }
    if (typeof v === 'object') { try { return JSON.stringify(v); } catch (e) { return ''; } }
    return String(v);
  }
  function asArray(v) { return Array.isArray(v) ? v : (v === null || v === undefined ? [] : [v]); }
  function or(v) { var s = str(v); return s === '' ? UNKNOWN : s; }
  function pick(list) {
    for (var i = 0; i < list.length; i++) { var s = str(list[i]); if (s) { return s; } }
    return '';
  }
  function num(v) {
    if (v === null || v === undefined || v === '') { return null; }
    var n = Number(v);
    return isFinite(n) ? n : null;
  }
  function escapeHtml(v) {
    var map = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
    return str(v).replace(/[&<>"']/g, function (c) { return map[c]; });
  }

  /* ---------- i18n：唯一映射来源 data/i18n.json（JS 内不建第二份表） ---------- */

  var I18N_URL = 'data/i18n.json';
  var i18nDict = null;

  function loadI18nNode() {
    if (typeof require !== 'function' || typeof __dirname !== 'string') { return null; }
    try {
      var fs = require('fs');
      var path = require('path');
      return JSON.parse(fs.readFileSync(path.join(__dirname, 'data', 'i18n.json'), 'utf8'));
    } catch (e) { return null; }
  }

  function setI18n(dict) {
    i18nDict = (dict && typeof dict === 'object') ? dict : null;
    return i18nDict;
  }

  function getI18n() {
    if (i18nDict) { return i18nDict; }
    if (typeof fetch === 'function' && !getI18n.loading) {
      getI18n.loading = true; // 浏览器：懒加载，载入后下次渲染生效
      try {
        fetch(I18N_URL)
          .then(function (res) { return res.ok ? res.json() : null; })
          .then(function (data) { if (data && typeof data === 'object') { i18nDict = data; } getI18n.loading = false; })
          .catch(function () { getI18n.loading = false; });
      } catch (e) { getI18n.loading = false; }
    }
    return null;
  }

  function mapTerm(group, value) {
    var raw = str(value);
    if (!raw) { return ''; }
    var dict = getI18n();
    var table = dict && dict[group];
    if (!table || typeof table !== 'object') {
      /* 包名没有官方中文时显示官方英文标识，不臆造中文；其它字段仍「未知」 */
      return group === 'sets' ? raw : UNKNOWN;
    }
    if (Object.prototype.hasOwnProperty.call(table, raw)) { return table[raw]; }
    var lower = raw.toLowerCase();
    for (var k in table) {
      if (!Object.prototype.hasOwnProperty.call(table, k)) { continue; }
      if (String(k).toLowerCase() === lower) { return table[k]; } // 大小写不敏感命中
      if (str(table[k]) === raw) { return table[k]; } // 值已是目标中文词
    }
    return group === 'sets' ? raw : UNKNOWN; // 包名回退官方标识；其它字段「未知」
  }
  function mapNation(v) { return mapTerm('nations', v); }
  function mapType(v) { return mapTerm('types', v); }
  function mapSet(v) { return mapTerm('sets', v); }

  i18nDict = loadI18nNode();

  /* ---------- 真实卡来源：data/cards-index.json（唯一数据源，按 id 查） ---------- */

  var CARD_INDEX_URL = 'data/cards-index.json';
  var cardIndexMap = null;

  function normalizeIndex(raw) {
    var map = Object.create(null);
    if (!raw || typeof raw !== 'object') { return map; }
    var list = [];
    if (Array.isArray(raw)) { list = raw; }
    else if (Array.isArray(raw.cards)) { list = raw.cards; }
    else if (Array.isArray(raw.items)) { list = raw.items; }
    else if (Array.isArray(raw.list)) { list = raw.list; }
    else {
      // {id: card} 形式
      for (var k in raw) {
        if (!Object.prototype.hasOwnProperty.call(raw, k)) { continue; }
        var v = raw[k];
        if (!v || typeof v !== 'object' || Array.isArray(v)) { continue; }
        map[String(k).toLowerCase()] = v;
        var vid = str(v.id);
        if (vid) { map[vid.toLowerCase()] = v; }
      }
      return map;
    }
    list.forEach(function (c) {
      if (!c || typeof c !== 'object' || Array.isArray(c)) { return; }
      var id = str(c.id != null ? c.id : (c.cardId != null ? c.cardId : c.card_id));
      if (!id) { return; }
      map[id.toLowerCase()] = c;
    });
    return map;
  }

  function loadCardsIndexNode() {
    if (typeof require !== 'function' || typeof __dirname !== 'string') { return null; }
    try {
      var fs = require('fs');
      var path = require('path');
      return JSON.parse(fs.readFileSync(path.join(__dirname, 'data', 'cards-index.json'), 'utf8'));
    } catch (e) { return null; }
  }

  function setCardsIndex(raw) {
    cardIndexMap = raw ? normalizeIndex(raw) : null;
    return cardIndexMap;
  }

  function getCardsIndex() {
    if (cardIndexMap) { return cardIndexMap; }
    var raw = loadCardsIndexNode();
    if (raw) { cardIndexMap = normalizeIndex(raw); return cardIndexMap; }
    if (typeof fetch === 'function' && !getCardsIndex.loading) {
      getCardsIndex.loading = true; // 浏览器：懒加载，载入后下次渲染生效
      try {
        fetch(CARD_INDEX_URL)
          .then(function (res) { return res.ok ? res.json() : null; })
          .then(function (data) { if (data) { cardIndexMap = normalizeIndex(data); } getCardsIndex.loading = false; })
          .catch(function () { getCardsIndex.loading = false; });
      } catch (e) { getCardsIndex.loading = false; }
    }
    return null;
  }

  function lookupCard(id) {
    var key = str(id);
    if (!key) { return null; }
    var map = getCardsIndex();
    if (!map) { return null; }
    var hit = map[key.toLowerCase()];
    return (hit && typeof hit === 'object') ? hit : null;
  }

  /* ---------- 段构造 ---------- */

  function section(key, title, lines, basisParts) {
    var out = [];
    for (var i = 0; i < asArray(lines).length; i++) { var s = str(lines[i]); if (s) { out.push(s); } }
    if (!out.length) { out.push(UNKNOWN); }
    var parts = [];
    for (var j = 0; j < asArray(basisParts).length; j++) { var b = str(basisParts[j]); if (b) { parts.push(b); } }
    return { key: key, title: title, lines: out, basis: parts.length ? parts.join('；') : UNKNOWN };
  }

  /* 真实卡字段别名：payload 优先，缺失字段回落到 cards-index.json 的同 id 卡 */
  var FIELD_ALIASES = {
    id: ['id', 'cardId', 'card_id'],
    name: ['name', 'nameZh', 'name_zh', 'cn', 'title'],
    type: ['type', 'kind', 'cardType', 'card_type'],
    nation: ['nation', 'faction', 'country'],
    cost: ['cost', 'mana', 'kredits'],
    attack: ['attack', 'power', 'atk'],
    defense: ['defense', 'defence', 'hp', 'health'],
    text: ['text', 'description', 'effect', 'rule'],
    set: ['set', 'setName', 'pack'],
    keywords: ['keywords', 'tags', 'traits', 'abilities'],
    count: ['count', 'copies', 'quantity']
  };

  function pickFrom(obj, names, isList) {
    if (!obj || typeof obj !== 'object') { return isList ? [] : ''; }
    for (var i = 0; i < names.length; i++) {
      var s = str(obj[names[i]]);
      if (s) { return s; }
    }
    return isList ? [] : '';
  }

  function mergeFields(primary, fallback) {
    var a = (primary && typeof primary === 'object') ? primary : {};
    var b = (fallback && typeof fallback === 'object') ? fallback : {};
    var out = {};
    for (var key in FIELD_ALIASES) {
      if (!Object.prototype.hasOwnProperty.call(FIELD_ALIASES, key)) { continue; }
      var isList = (key === 'keywords');
      var got = pickFrom(a, FIELD_ALIASES[key], isList);
      if (!got) { got = pickFrom(b, FIELD_ALIASES[key], isList); }
      out[key] = got;
    }
    return out;
  }

  function mapKeyword(value) {
    var raw = str(value);
    if (!raw) { return ''; }
    var dict = getI18n();
    var key = raw.split(':')[0];
    var hide = dict && dict.keywordsHide;
    if (Array.isArray(hide) && hide.indexOf(key) >= 0) { return ''; } // 内部标记不展示
    var table = dict && dict.keywords;
    if (table && typeof table === 'object') {
      if (Object.prototype.hasOwnProperty.call(table, key)) { return table[key]; }
      var low = key.toLowerCase();
      for (var k in table) {
        if (Object.prototype.hasOwnProperty.call(table, k)
          && String(k).toLowerCase() === low) { return table[k]; }
      }
    }
    return raw; // 词表没有：显示官方标识，不臆造中文
  }

  function keywordText(list) {
    var mapped = (list || []).map(mapKeyword).filter(function (item) { return !!item; });
    return mapped.length ? mapped.join('、') : '';
  }

  function keywordList(primary, fallback) {
    var aliases = ['keywords', 'tags', 'traits', 'abilities'];
    var objs = [primary, fallback];
    for (var o = 0; o < objs.length; o++) {
      var obj = (objs[o] && typeof objs[o] === 'object') ? objs[o] : {};
      for (var i = 0; i < aliases.length; i++) {
        var raw = obj[aliases[i]];
        if (raw === null || raw === undefined || raw === '') { continue; }
        if (Array.isArray(raw)) {
          var arr = raw.map(str).filter(Boolean);
          if (arr.length) { return arr; }
          continue;
        }
        var one = str(raw);
        if (one) { return one.split(/[、,，;；|]/).map(function (x) { return x.trim(); }).filter(Boolean); }
      }
    }
    return [];
  }

  function normalize(mode, payload) {
    var p = (payload && typeof payload === 'object') ? payload : {};
    var subject = mode === 'deck' ? (p.deck || p) : (p.card || p);
    if (!subject || typeof subject !== 'object') { subject = {}; }

    // 按 id 查真实卡：外层 payload 也可能直接给 cardId / id
    var subjectId = pick([subject.id, subject.cardId, subject.card_id,
      (mode !== 'deck') ? p.cardId : '', (mode !== 'deck') ? p.card_id : '', p.cardId, p.card_id]);
    var ref = lookupCard(subjectId);
    var merged = mergeFields(subject, ref);
    if (!merged.name && mode === 'cards') { merged.name = '卡牌列表'; }

    var cards = asArray(subject.cards || p.cards).map(function (c) {
      if (c && typeof c === 'object' && !Array.isArray(c)) {
        var cid = pick([c.id, c.cardId, c.card_id]);
        var cref = lookupCard(cid);
        var mc = mergeFields(c, cref);
        return {
          id: cid || mc.id,
          name: pick([mc.name, cid]),
          count: num(mc.count),
          cost: num(mc.cost),
          type: pick([mc.type, cref && cref.type]),
          nation: pick([mc.nation, cref && cref.nation]),
          keywords: keywordList(mc, cref),
          resolved: !!cref
        };
      }
      var raw = str(c);
      var sref = lookupCard(raw);
      var sm = mergeFields({}, sref);
      return {
        id: raw,
        name: pick([sm.name, raw]),
        count: null,
        cost: num(sm.cost),
        resolved: !!sref
      };
    });

    var items = asArray(subject.items || p.items || subject.list).map(function (it) {
      if (it && typeof it === 'object' && !Array.isArray(it)) {
        var iid = pick([it.id, it.cardId, it.card_id]);
        var iref = lookupCard(iid);
        var im = mergeFields(it, iref);
        return { id: iid, name: pick([im.name, iid]), resolved: !!iref };
      }
      var key = str(it);
      var kref = lookupCard(key);
      var km = mergeFields({}, kref);
      return { id: key, name: pick([km.name, key]), resolved: !!kref };
    });

    var veteran = null;
    if (mode === 'single' && p.veteran && p.veteran.card) {
      var v = p.veteran.card;
      veteran = {
        id: str(v.id || (p.veteran && p.veteran.id)),
        name: str(v.name),
        cost: num(v.cost),
        attack: num(v.attack),
        defense: num(v.defense),
        text: str(v.text)
      };
    }
    var declaredSource = pick([p.source, subject.source, subject.basis, p.basis]);
    var resolvedCount = cards.filter(function (c) { return c.resolved; }).length;
    var source = declaredSource || (ref ? (CARD_INDEX_URL + '#' + subjectId)
      : ((mode === 'deck' && resolvedCount) ? (CARD_INDEX_URL + '（逐卡按 id 查）') : ''));
    return {
      mode: mode,
      payload: p,
      subject: subject,
      ref: ref,
      cardRef: ref ? (CARD_INDEX_URL + '#' + subjectId) : '',
      cards: cards,
      items: items,
      resolvedCount: resolvedCount,
      itemsResolved: items.filter(function (i) { return i.resolved; }).length,
      keywords: keywordList(subject, ref),
      name: merged.name,
      id: pick([merged.id, subjectId]),
      type: merged.type,
      nation: merged.nation,
      cost: merged.cost,
      attack: merged.attack,
      defense: merged.defense,
      text: merged.text,
      count: merged.count,
      veteran: veteran,
      maxCopies: num(p.maxCopies != null ? p.maxCopies : subject.maxCopies),
      set: merged.set,
      source: source
    };
  }

  function deckStats(n) {
    var total = 0, known = 0, missing = 0, costSum = 0, costKnown = 0;
    n.cards.forEach(function (c) {
      if (c.count === null) { missing++; } else { total += c.count; known++; }
      if (c.cost !== null) { costSum += c.cost * (c.count || 1); costKnown += (c.count || 1); }
    });
    return {
      kinds: n.cards.length,
      total: known ? total : null,
      missingCount: missing,
      avgCost: costKnown ? (costSum / costKnown) : null
    };
  }

  function buildBaseSections(n, mode) {
    var list = [];
    var unknownMode = MODES.indexOf(mode) < 0;

    // 1 当前对象
    list.push(section('subject', BASE_TITLES[0], [
      '模式：' + or(mode) + (unknownMode ? '（未知模式）' : ''),
      '名称：' + or(n.name),
      'id：' + or(n.id),
      '类型 / 国家：' + or(mapType(n.type)) + ' / ' + or(mapNation(n.nation)),
      '卡包：' + or(mapSet(n.set)),
      '数据源：' + or(n.source)
    ].concat(n.id ? ['卡查询：' + n.id + (n.cardRef ? '（cards-index.json 命中）' : '（cards-index.json 未命中）')] : [])
      .concat(n.veteran ? ['老兵形态：' + or(n.veteran.name) + '（' + or(n.veteran.id) + '）'] : []),
    [n.cardRef || n.source]));

    // 2 关键数据
    var key = [];
    var stats = deckStats(n);
    if (mode === 'deck') {
      key.push('卡种数：' + (stats.kinds ? stats.kinds : UNKNOWN));
      key.push('总张数：' + (stats.total === null ? UNKNOWN : stats.total));
      key.push('平均费用：' + (stats.avgCost === null ? UNKNOWN : stats.avgCost.toFixed(2)));
      if (stats.kinds) {
        key.push('真实卡命中：' + n.resolvedCount + '/' + stats.kinds + '（按 id 查 cards-index.json）');
      }
    } else if (mode === 'cards') {
      key.push('结果数：' + (n.items.length ? n.items.length : UNKNOWN));
      key.push('当前视图：' + or(n.name));
    } else {
      key.push('费用：' + or(n.cost));
      key.push('攻击 / 防御：' + or(n.attack) + ' / ' + or(n.defense));
      key.push('数量：' + or(n.count));
      if (n.veteran) {
        key.push('老兵：费用 ' + or(n.veteran.cost) + '，攻防 '
          + or(n.veteran.attack) + ' / ' + or(n.veteran.defense));
      }
    }
    list.push(section('numbers', BASE_TITLES[1], key, [
      mode === 'deck' ? (n.cards.length ? 'payload.cards 逐张统计' : '') :
        (mode === 'cards' ? (n.items.length ? 'payload.items 计数' : '') :
          (num(n.cost) !== null || num(n.attack) !== null || num(n.defense) !== null ? 'payload 数值字段' : ''))
    ]));

    // 3 规则与关键词
    var deckKeywords = [];
    if (mode === 'deck') {
      var seenKeywords = {};
      n.cards.forEach(function (card) {
        (card.keywords || []).forEach(function (raw) {
          var label = mapKeyword(raw);
          if (label && !seenKeywords[label]) { seenKeywords[label] = 1; deckKeywords.push(label); }
        });
      });
    }
    list.push(section('rules', BASE_TITLES[2], mode === 'deck'
      ? [
        '关键词：' + (deckKeywords.length ? deckKeywords.join('、') : UNKNOWN),
        '文本：' + (n.cards.length
          ? '卡组含 ' + n.cards.length + ' 种卡；单卡文本见「单卡」模式或点卡牌库'
          : UNKNOWN)
      ]
      : [
        '关键词：' + (keywordText(n.keywords) || UNKNOWN),
        '文本：' + or(n.text)
      ].concat(n.veteran && n.veteran.text ? ['老兵文本：' + n.veteran.text] : []), [mode === 'deck'
      ? (deckKeywords.length ? 'payload.cards[].keywords（词表映射）' : '')
      : (n.keywords.length || n.text ? 'payload.keywords / payload.text' : '')]));

    // 4 校验结果
    var issues = [];
    if (!n.name) { issues.push('缺少名称'); }
    if (mode === 'deck' && !n.cards.length) { issues.push('卡组为空（payload.cards 缺失）'); }
    if (mode === 'cards' && !n.items.length) { issues.push('列表为空（payload.items 缺失）'); }
    if (stats.missingCount) { issues.push('有 ' + stats.missingCount + ' 张卡未标张数'); }
    if (n.cost && num(n.cost) === null) { issues.push('费用非数值：' + n.cost); }
    if (num(n.cost) !== null && num(n.cost) < 0) { issues.push('费用为负：' + n.cost); }
    if (n.attack && num(n.attack) === null) { issues.push('攻击非数值：' + n.attack); }
    if (n.defense && num(n.defense) === null) { issues.push('防御非数值：' + n.defense); }
    if (n.maxCopies !== null) {
      n.cards.forEach(function (c) {
        if (c.count !== null && c.count > n.maxCopies) {
          issues.push('「' + (c.name || UNKNOWN) + '」' + c.count + '张 超过上限 ' + n.maxCopies + '张');
        }
      });
    }
    if (n.id && !n.cardRef) { issues.push('id 在 cards-index.json 未命中：' + n.id); }
    if (mode === 'deck' && n.cards.length && n.resolvedCount < n.cards.length) {
      issues.push('有 ' + (n.cards.length - n.resolvedCount) + ' 张卡在 cards-index.json 未命中');
    }
    if (mode === 'cards' && n.items.length && n.itemsResolved < n.items.length) {
      issues.push('有 ' + (n.items.length - n.itemsResolved) + ' 张卡在 cards-index.json 未命中');
    }
    list.push(section('checks', BASE_TITLES[3], issues.length ? issues : ['无（字段齐全，未发现数值异常）'],
      [issues.length ? 'payload 字段校验 + cards-index.json 按 id 查' : (n.cardRef ? n.cardRef + ' 字段齐全' : (n.source ? 'payload 字段齐全' : ''))]));

    // 5 已知缺口
    var gaps = [];
    if (mode === 'deck') {
      if (!n.cards.length) { gaps.push('缺卡组清单'); }
      if (n.cards.length && n.resolvedCount < n.cards.length) {
        gaps.push('有 ' + (n.cards.length - n.resolvedCount) + ' 张卡未在 cards-index.json 命中');
      }
      if (stats.total === null) { gaps.push('缺总张数'); }
    } else {
      if (!n.id) { gaps.push('缺 id'); } else if (!n.cardRef) { gaps.push('id 未在 cards-index.json 命中：' + n.id); }
      if (!n.type) { gaps.push('缺类型'); }
      if (!n.text) { gaps.push('缺卡面文本'); }
      if (mode !== 'cards' && !n.cost) { gaps.push('缺费用'); }
      if (mode === 'cards' && !n.items.length) { gaps.push('缺卡牌列表'); }
    }
    list.push(section('gaps', BASE_TITLES[4], gaps.length ? gaps : ['无已知缺口'],
      [gaps.length ? 'payload 字段缺失清单' : (n.source ? 'payload 字段齐全' : '')]));

    // 6 下一步
    var next = [];
    if (gaps.length) { next.push('补齐：' + gaps.join('、')); }
    if (issues.length) { next.push('处理校验项：' + issues.join('；')); }
    if (!next.length) { next.push('保持现状，导出/入卡组前复跑一次校验'); }
    list.push(section('next', BASE_TITLES[5], next,
      [gaps.length || issues.length ? '上两段缺口与校验结果' : (n.source ? 'payload 字段齐全' : '')]));

    return list;
  }

  /* 第 7 段（仅卡组）：改进建议 —— 每项必须是「卡名 × 数量」，卡名按 id 查 cards-index.json */
  function buildDeckAdvice(n) {
    var sugg = asArray(n.payload.suggestions || n.subject.suggestions || n.payload.advice || n.subject.advice);
    var lines = [];
    var basis = [];
    function adviceLine(name, count, why) {
      var qty = (count === null || count === undefined) ? '张数未知' : (count + '张');
      return '「' + name + '」× ' + qty + (why ? '：' + why : '');
    }
    sugg.forEach(function (it) {
      if (it && typeof it === 'object' && !Array.isArray(it)) {
        var sid = pick([it.id, it.cardId, it.card_id]);
        var sref = lookupCard(sid);
        var sm = mergeFields(it, sref);
        var nm = pick([sm.name, str(it.card), sid]);
        if (!nm) { return; }
        var cnt = num(pick([it.count, it.copies, it.quantity, it.to, it.target]));
        if (cnt === null && n.cards.length) {
          for (var i = 0; i < n.cards.length; i++) {
            if ((sid && n.cards[i].id === sid) || (n.cards[i].name === nm && n.cards[i].count !== null)) {
              cnt = n.cards[i].count;
              break;
            }
          }
        }
        lines.push(adviceLine(nm, cnt, pick([it.reason, it.why, it.action])));
        return;
      }
      var s = str(it);
      if (s) { lines.push(s); }
    });
    if (sugg.length) { basis.push('payload.suggestions（卡名/张数按 cards-index.json 复核）'); }

    if (!lines.length && n.cards.length) {
      var ranked = n.cards.slice().filter(function (c) { return c.name; })
        .sort(function (a, b) { return (b.count === null ? -1 : b.count) - (a.count === null ? -1 : a.count); })
        .slice(0, 3);
      ranked.forEach(function (c) {
        var why = (c.count !== null && c.count >= 3)
          ? '高频核心，建议保留并复核数量'
          : '按对局需求调整数量';
        lines.push(adviceLine(c.name, c.count, why));
      });
      if (lines.length) { basis.push('payload.cards 张数排序（卡名按 id 查 cards-index.json）'); }
    }

    return section('advice', DECK_TITLE, lines.length ? lines : [UNKNOWN], basis);
  }

  function buildSections(mode, payload) {
    var m = str(mode) || 'cards';
    var n = normalize(m, payload);
    var list = buildBaseSections(n, m);
    if (m === 'deck') { list.push(buildDeckAdvice(n)); }
    return list;
  }

  function renderSections(mode, sections) {
    var out = [];
    out.push('<div class="sess" data-mode="' + escapeHtml(mode) + '" data-sections="' + sections.length + '">');
    sections.forEach(function (sec, i) {
      out.push('<section class="sess-sec" data-sec="' + escapeHtml(sec.key) + '">');
      out.push('<h2 class="sess-title">' + (i + 1) + '. ' + escapeHtml(sec.title) + '</h2>');
      out.push('<ul class="sess-lines">');
      sec.lines.forEach(function (l) { out.push('<li>' + escapeHtml(l) + '</li>'); });
      out.push('</ul>');
      out.push('<p class="sess-basis">依据：' + escapeHtml(sec.basis) + '</p>');
      out.push('</section>');
    });
    out.push('</div>');
    return out.join('\n');
  }

  function resolveRoot(doc) {
    if (!doc) { return null; }
    var right = null;
    try {
      right = (typeof doc.getElementById === 'function' ? doc.getElementById('right') : null) ||
        (typeof doc.querySelector === 'function' ? doc.querySelector('#right') : null);
    } catch (e) { right = null; }
    if (!right) { return null; }
    var inner = null;
    try { inner = typeof right.querySelector === 'function' ? right.querySelector('[data-role="session-root"]') : null; } catch (e2) { inner = null; }
    return inner || right;
  }

  /* 统一入口：入参 {mode, payload}，输出到 #right */
  function renderSession(opts, doc) {
    var o = opts || {};
    var mode = str(o.mode) || 'cards';
    var sections = buildSections(mode, o.payload);
    var html = renderSections(mode, sections);
    var target = doc || (typeof document !== 'undefined' ? document : null);
    var root = resolveRoot(target);
    var mounted = false;
    if (root) { root.innerHTML = html; mounted = true; }
    return { mode: mode, sectionCount: sections.length, sections: sections, html: html, mounted: mounted, root: root };
  }

  /* ---------- 自测 ---------- */
  function selftest() {
    var fails = 0, passes = 0, skips = 0;
    function log(s) { if (typeof console !== 'undefined' && console.log) { console.log(s); } }
    function ok(cond, label) { if (cond) { passes++; } else { fails++; log('FAIL ' + label); } }
    function skip(label) { skips++; log('SKIP ' + label); }

    /* 真实卡来源 = data/cards-index.json：这里注入同构索引，单卡/卡组只给 id，字段全靠查表 */
    var FIXTURE = [
      { id: 'k1', name: '霜狼步兵', type: 'infantry', nation: 'Germany', set: 'Base', cost: 2, attack: 2, defense: 3, keywords: ['冲锋'], text: '部署：抽一张牌。' },
      { id: 'k2', name: '闪电战', type: 'order', nation: 'Germany', set: 'Base', cost: 1, attack: 0, defense: 0, text: '本回合友军 +1 攻击。' },
      { id: 'k3', name: '虎式坦克', type: 'tank', nation: 'Germany', set: 'Base', cost: 6, attack: 6, defense: 6, text: '重甲。' }
    ];
    setCardsIndex(FIXTURE);
    ok(lookupCard('k1') && str(lookupCard('k1').name) === '霜狼步兵', '按 id 查 cards-index.json 命中');
    ok(lookupCard('nope') === null, '按 id 查未命中返回 null');

    var single = { cardId: 'k1' };
    var deck = {
      deck: {
        name: '德式示例组', maxCopies: 3,
        cards: [{ id: 'k1', count: 3 }, { id: 'k2', count: 2 }, { id: 'k3', count: 4 }],
        suggestions: [{ id: 'k2', count: 3, reason: '核心节奏牌' }, { name: '虎式坦克', count: 2, reason: '超过上限需减' }]
      }
    };
    var deckNoSugg = { deck: { name: '无建议卡组', cards: [{ id: 'k1', count: 3 }, { id: 'k2', count: 1 }] } };

    function titles(secs) { return secs.map(function (s) { return s.title; }); }

    var s = buildSections('single', single);
    ok(s.length === 6, 'single 段数应为 6，实际 ' + s.length);
    ok(titles(s).join('|') === BASE_TITLES.join('|'), 'single 标题应为固定 6 段');
    ok(s.every(function (x) { return typeof x.basis === 'string' && x.basis.length > 0; }), 'single 每段有依据');

    // i18n：唯一来源 data/i18n.json；包名未命中回退官方英文标识（不臆造中文），其它字段未命中「未知」（缺文件则跳过断言）
    if (!getI18n()) {
      skip('i18n 断言：data/i18n.json 在当前环境不可用');
    } else {
      var sLine = s[0].lines.join(' | ');
      ok(sLine.indexOf('类型 / 国家：步兵 / 德国') >= 0, '类型/国家经 i18n 映射：' + sLine.slice(0, 80));
      ok(sLine.indexOf('Germany') < 0 && sLine.indexOf('infantry') < 0, '不回退英文原文');
      var unmapped = buildSections('single', { card: { id: 'u1', name: '测试卡', type: 'vehicle', nation: 'Spain', set: 'Mystery Box' } });
      var uLine = unmapped[0].lines.join(' | ');
      ok(uLine.indexOf('类型 / 国家：未知 / 未知') >= 0, '未命中类型/国家显示「未知」：' + uLine.slice(0, 80));
      ok(uLine.indexOf('卡包：Mystery Box') >= 0, '未命中卡包回退官方标识（不臆造中文）');
      ok(uLine.indexOf('Spain') < 0 && uLine.indexOf('Mystery Box') >= 0, '国家未知仍「未知」，包名回退官方标识');
      var mapped = buildSections('single', { card: { id: 'm1', name: '测试卡', type: 'tank', nation: 'Soviet', set: 'Base' } });
      var mLine = mapped[0].lines.join(' | ');
      ok(mLine.indexOf('类型 / 国家：坦克 / 苏联') >= 0 && mLine.indexOf('卡包：基础') >= 0, '固定用词 Soviet/tank/Base：' + mLine.slice(0, 80));
      ok(mapNation('USA') === '美国' && mapNation('Japan') === '日本' && mapType('artillery') === '炮兵' && mapType('fighter') === '战斗机',
        '固定用词 USA/Japan/artillery/fighter（社区站词表）');
      ok(mapNation('Narnia') === UNKNOWN && mapSet('') === '' && mapType('whatever') === UNKNOWN
      && mapSet('Nope') === 'Nope', '非包名字段未命中→未知；包名未命中→官方标识；空值留空');
      ok(getI18n().nations && getI18n().nations.Soviet === '苏联', '映射来源为 data/i18n.json');
    }

    var c = buildSections('cards', { items: [{ id: 'k1' }, 'k2'] });
    ok(c.length === 6 && titles(c).join('|') === BASE_TITLES.join('|'), 'cards 复用 6 段模板');
    ok(c[1].lines.join(' ').indexOf('结果数：2') >= 0, 'cards 列表项按 id 查表');

    var d = buildSections('diy', { card: { id: 'diy-1', name: '自定义卡', cost: 3, type: '指令' } });
    ok(d.length === 6 && titles(d).join('|') === BASE_TITLES.join('|'), 'diy 复用同一渲染函数 6 段');
    ok((renderSections('diy', d).match(/<section /g) || []).length ===
      (renderSections('single', buildSections('single', single)).match(/<section /g) || []).length, 'diy 与 single 走同一段模板');

    var k = buildSections('deck', deck);
    ok(k.length === 7, 'deck 段数应为 7，实际 ' + k.length);
    ok(titles(k).slice(0, 6).join('|') === BASE_TITLES.join('|') && k[6].title === DECK_TITLE, 'deck 前 6 段同模板 + 第 7 段改进建议');
    var adv = k[6].lines;
    ok(adv.length > 0 && adv.every(function (l) { return /^「.+」× (\d+张|张数未知)/.test(l); }),
      '改进建议每项都是「卡名 × 数量」：' + adv.join(' | ').slice(0, 80));
    ok(adv.join(' | ').indexOf('「闪电战」× 3张') >= 0, 'suggestions 按 id 查名 + 张数');
    ok(adv.join(' | ').indexOf('「虎式坦克」× 2张') >= 0, 'suggestions 直接给名 + 张数');
    ok(k[1].lines.join(' ').indexOf('真实卡命中：3/3') >= 0, '卡组关键数据显示真实卡命中 3/3');

    var k2 = buildSections('deck', deckNoSugg);
    ok(/「霜狼步兵」× 3张/.test(k2[6].lines.join(' | ')), '无 suggestions 时从 payload.cards 推导卡名+张数');

    var empty = buildSections('single', {});
    ok(empty.every(function (x) { return x.basis === UNKNOWN || x.basis.length > 0; }), '空 payload 每段仍有依据行');
    ok(empty[0].lines.join('').indexOf(UNKNOWN) >= 0, '空 payload 写「未知」');

    var htmlSingle = renderSections('single', s);
    ok((htmlSingle.match(/<h2 /g) || []).length === 6, 'single 渲染出 6 个固定中文标题');
    ok((htmlSingle.match(/依据：/g) || []).length === 6, 'single 每段含「依据：」行');

    /* 真实 data/cards-index.json 可用时，再按真实 id 复核一遍；当前环境缺文件则跳过 */
    setCardsIndex(null);
    var rawIndex = loadCardsIndexNode();
    var rawList = Array.isArray(rawIndex) ? rawIndex : (rawIndex && Array.isArray(rawIndex.cards) ? rawIndex.cards : null);
    var realId = '';
    if (rawList) {
      for (var ri = 0; ri < rawList.length; ri++) {
        var rcId = str(rawList[ri] && rawList[ri].id);
        if (rcId) { realId = rcId; break; }
      }
    }
    if (!realId) {
      skip('真实 cards-index.json 复核：当前环境无可用 data/cards-index.json');
    } else {
      var real1 = buildSections('single', { cardId: realId });
      ok(real1.length === 6 && real1[0].basis.indexOf(CARD_INDEX_URL + '#' + realId) >= 0, '真实卡按 id 命中：' + realId);
      ok(real1[0].lines.join(' ').indexOf('名称：未知') < 0, '真实卡有名称：' + realId);
      var realDeck = buildSections('deck', { deck: { cards: [{ id: realId, count: 2 }, { id: realId, count: 1 }] } });
      ok(realDeck.length === 7 && realDeck[6].lines.length > 0, '真实卡组出 7 段含改进建议：' + realId);
      ok(realDeck[6].lines.join(' ').indexOf('× 2张') >= 0, '真实卡组建议为「卡名 × 数量」');
    }

    var html = renderSections('deck', k);
    ok((html.match(/<h2 /g) || []).length === 7, 'deck 渲染出 7 个固定标题');
    ok((html.match(/依据：/g) || []).length === 7, 'deck 每段含「依据：」行');

    var child = { innerHTML: '' };
    var right = { innerHTML: '', querySelector: function (sel) { return sel === '[data-role="session-root"]' ? child : null; } };
    var doc = { getElementById: function (id) { return id === 'right' ? right : null; } };
    var res = renderSession({ mode: 'deck', payload: deck }, doc);
    ok(res.mounted === true && res.root === child && /改进建议/.test(child.innerHTML), 'renderSession 输出到 #right');

    var doc2 = { getElementById: function (id) { return id === 'right' ? right2 : null; }, querySelector: function () { return null; } };
    var right2 = { innerHTML: '', querySelector: function () { return null; } };
    ok(renderSession({ mode: 'single', payload: single }, doc2).root === right2, '#right 无 session-root 时直接写 #right');

    log('selftest: ' + passes + ' passed, ' + fails + ' failed, ' + skips + ' skipped');
    return fails;
  }

  return {
    BASE_TITLES: BASE_TITLES,
    DECK_TITLE: DECK_TITLE,
    MODES: MODES,
    UNKNOWN: UNKNOWN,
    I18N_URL: I18N_URL,
    CARD_INDEX_URL: CARD_INDEX_URL,
    setI18n: setI18n,
    getI18n: getI18n,
    setCardsIndex: setCardsIndex,
    getCardsIndex: getCardsIndex,
    lookupCard: lookupCard,
    mapNation: mapNation,
    mapType: mapType,
    mapSet: mapSet,
    buildSections: buildSections,
    renderSections: renderSections,
    renderSession: renderSession,
    selftest: selftest
  };
});
