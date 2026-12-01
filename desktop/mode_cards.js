/* KDIY 卡牌库模式（API-03c 静态索引版）：
   从 ./data/cards-index.json 一次性加载 {total, gen, generated_at, items}，
   在本地按 卡包/类型/国家/费用 筛选并渲染列表与计数，不再请求 /api/cards。
   索引由 tools/mvp/export_cards_index.py 生成：
     python tools/mvp/export_cards_index.py --db <sqlite 绝对路径> -o desktop/data/cards-index.json --expect-total 1646 */
(function () {
  "use strict";

  var KDIY = window.KDIY;
  if (!KDIY || typeof KDIY.registerMode !== "function") return;

  var INDEX_URL = "./data/cards-index.json";
  var VETERANS_URL = "./data/cards-veterans.json";
  var POOLS_URL = "./data/cards-pools.json";
  var RARITIES_URL = "./data/cards-rarities.json";
  var USAGE_URL = "./data/cards-usage.json";
  var I18N_URL = "./data/i18n.json";
  var UNKNOWN_LABEL = "未知";
  var i18n = null; // 唯一映射来源：data/i18n.json（JS 内不维护第二份映射表）
  var veterans = null; // base_id -> vet_id（data/cards-veterans.json）
  var pools = null; // card_id -> active/reserve（data/cards-pools.json）
  var rarities = null; // card_id -> Standard/Limited/Special/Elite（data/cards-rarities.json）
  var usage = null; // card_id -> {collectible, reserved, only_spawnable}
  var vetIds = Object.create(null); // vet_id 集合：列表里不再单列老兵形态
  var GROUP_FOR_FIELD = { set: "sets", type: "types", nation: "nations", pool: "pools", rarity: "rarities" };
  var FIELDS = [
    { key: "pool", label: "卡池", type: "select" },
    { key: "set", label: "卡包", type: "select" },
    { key: "type", label: "类型", type: "select" },
    { key: "nation", label: "国家", type: "select" },
    { key: "rarity", label: "稀有度", type: "select" },
    { key: "cost", label: "费用", type: "text", placeholder: "如 3 / 2-4 / <=2" }
  ];

  var state = { pool: "", set: "", type: "", nation: "", rarity: "", cost: "" };
  var index = null; // 静态索引全文
  var seq = 0;
  var timer = null;
  var rootEl = null;
  /* K2：筛选槽在左栏；中栏只留列表与命中数。未传 filterRoot 时退回旧行为（同一个根）。 */
  var filterEl = null;

  function scope() {
    var out = [rootEl];
    if (filterEl && filterEl !== rootEl) out.push(filterEl);
    return out;
  }

  function queryOne(selector) {
    var roots = scope();
    for (var i = 0; i < roots.length; i++) {
      if (!roots[i]) continue;
      var el = roots[i].querySelector(selector);
      if (el) return el;
    }
    return null;
  }

  function queryAll(selector) {
    var out = [];
    scope().forEach(function (root) {
      if (!root) return;
      root.querySelectorAll(selector).forEach(function (el) { out.push(el); });
    });
    return out;
  }

  function esc(value) {
    return String(value === null || value === undefined ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function fetchJSON(url) {
    if (typeof KDIY.fetchJSON === "function") return KDIY.fetchJSON(url);
    return fetch(url).then(function (res) {
      if (!res.ok) throw new Error("HTTP " + res.status + " " + url);
      return res.json();
    });
  }

  /* ---------------- i18n（只读 data/i18n.json） ---------------- */
  function t(group, value) {
    var raw = value === null || value === undefined ? "" : String(value).trim();
    if (!raw) return UNKNOWN_LABEL;
    var table = i18n && i18n[group];
    if (!table || typeof table !== "object") {
      /* 包名没有官方中文时显示官方英文标识，不臆造中文 */
      return group === "sets" ? raw : UNKNOWN_LABEL;
    }
    if (Object.prototype.hasOwnProperty.call(table, raw)) return table[raw];
    var lower = raw.toLowerCase();
    for (var k in table) {
      if (!Object.prototype.hasOwnProperty.call(table, k)) continue;
      if (String(k).toLowerCase() === lower) return table[k]; // 大小写不敏感命中
      if (String(table[k]) === raw) return table[k]; // 值已是目标中文词
    }
    /* 未命中：包名回退官方标识；其它字段保持「未知」 */
    return group === "sets" ? raw : UNKNOWN_LABEL;
  }

  function fieldLabel(key, value) {
    var group = GROUP_FOR_FIELD[key];
    if (!group) return value === null || value === undefined ? UNKNOWN_LABEL : String(value);
    return t(group, value);
  }

  function loadI18n() {
    if (i18n) return;
    fetchJSON(I18N_URL)
      .then(function (data) {
        if (data && typeof data === "object") {
          i18n = data;
          applyLocal();
        }
      })
      .catch(function () {
        i18n = null; // 映射缺失：渲染一律「未知」
        applyLocal();
      });
  }

  function fetchVeterans() {
    if (veterans) return Promise.resolve(veterans);
    return fetchJSON(VETERANS_URL)
      .then(function (data) {
        veterans = (data && data.items) || {};
        vetIds = Object.create(null);
        Object.keys(veterans).forEach(function (base) {
          vetIds[String(veterans[base])] = true;
        });
        return veterans;
      })
      .catch(function () {
        veterans = {};
        vetIds = Object.create(null);
        return veterans;
      });
  }

  function fetchPools() {
    if (pools) return Promise.resolve(pools);
    return fetchJSON(POOLS_URL)
      .then(function (data) {
        pools = (data && data.items) || {};
        return pools;
      })
      .catch(function () { pools = {}; return pools; });
  }

  function fetchRarities() {
    if (rarities) return Promise.resolve(rarities);
    return fetchJSON(RARITIES_URL)
      .then(function (data) {
        rarities = (data && data.items) || {};
        return rarities;
      })
      .catch(function () { rarities = {}; return rarities; });
  }

  function fetchUsage() {
    if (usage) return Promise.resolve(usage);
    return fetchJSON(USAGE_URL)
      .then(function (data) {
        usage = (data && data.items) || {};
        return usage;
      })
      .catch(function () { usage = {}; return usage; });
  }

  /* 卡牌库只列“可独立存在”的卡：可构筑（官方列表）且不是老兵形态。
     可构筑资格只认 cards-usage.json 的 collectible；不要用 OnlySpawnable 属性判断
     ——44 张老兵单位的基础卡 attributes 里也带这个标记，会误伤基础卡。 */
  function isVisible(item) {
    if (isVetCard(item)) return false;
    var meta = usage && usage[String(item && item.id ? item.id : "")];
    if (meta && meta.collectible === false) return false;
    return true;
  }

  function visibleTotal() {
    return ((index && index.items) || []).filter(isVisible).length;
  }

  function rarityOf(item) {
    var id = typeof item === "string" ? item : String(item && item.id ? item.id : "");
    return (rarities && rarities[id]) || (item && item.rarity) || "";
  }

  function poolOf(item) {
    var id = typeof item === "string" ? item : String(item && item.id ? item.id : "");
    var value = (pools && pools[id]) || (item && item.pool) || "";
    return value ? String(value) : "active";
  }

  function veteranOf(item) {
    var id = typeof item === "string" ? item : String(item && item.id ? item.id : "");
    return (veterans && veterans[id]) || "";
  }

  function isVetCard(item) {
    var id = typeof item === "string" ? item : String(item && item.id ? item.id : "");
    return !!vetIds[id];
  }

  /* ---------------- 本地筛选 ---------------- */
  function costValue(cost) {
    if (cost === null || cost === undefined || cost === "") return null;
    var num = Number(cost);
    return isNaN(num) ? null : num;
  }

  function matchCost(cost, expr) {
    var text = String(expr || "").replace(/\s+/g, "");
    if (!text) return true;
    var value = costValue(cost);
    var range = /^(-?\d+(?:\.\d+)?)-(-?\d+(?:\.\d+)?)$/.exec(text);
    if (range) {
      if (value === null) return false;
      var low = Number(range[1]);
      var high = Number(range[2]);
      return value >= Math.min(low, high) && value <= Math.max(low, high);
    }
    var cmp = /^(<=|>=|<|>|=)?(-?\d+(?:\.\d+)?)$/.exec(text);
    if (!cmp) return false; // 表达式不合法：不匹配任何卡
    if (value === null) return false;
    var target = Number(cmp[2]);
    switch (cmp[1]) {
      case "<=": return value <= target;
      case ">=": return value >= target;
      case "<": return value < target;
      case ">": return value > target;
      default: return value === target;
    }
  }

  function itemMatches(item) {
    if (state.pool && poolOf(item) !== String(state.pool)) return false;
    if (state.rarity && rarityOf(item) !== String(state.rarity)) return false;
    if (state.set && String(item.set) !== String(state.set)) return false;
    if (state.type && String(item.type) !== String(state.type)) return false;
    if (state.nation && String(item.nation) !== String(state.nation)) return false;
    return matchCost(item.cost, state.cost);
  }

  function filtered() {
    var items = (index && index.items) || [];
    /* 老兵形态与基础卡视为同一张卡：列表只留基础卡，老兵数据在单卡页展示 */
    return items.filter(function (item) {
      return isVisible(item) && itemMatches(item);
    });
  }

  function optionValues(key) {
    var items = ((index && index.items) || []).filter(isVisible);
    var counts = {};
    var order = [];
    items.forEach(function (item) {
      var value = key === "pool" ? poolOf(item) : (key === "rarity" ? rarityOf(item) : item[key]);
      if (value === null || value === undefined || value === "") return;
      var text = String(value);
      if (!Object.prototype.hasOwnProperty.call(counts, text)) {
        counts[text] = 0;
        order.push(text);
      }
      counts[text] += 1;
    });
    order.sort(function (a, b) {
      return a.localeCompare(b, "zh-Hans-CN");
    });
    return order.map(function (value) {
      return { value: value, count: counts[value] };
    });
  }

  /* ---------------- 渲染骨架 ---------------- */
  function filterHTML() {
    var parts = ['<div class="cards-toolbar">'];
    FIELDS.forEach(function (field) {
      parts.push('<div class="cards-field">');
      parts.push('<label for="f-' + field.key + '">' + esc(field.label) + "</label>");
      if (field.type === "select") {
        parts.push(
          '<select id="f-' +
            field.key +
            '" data-filter="' +
            field.key +
            '"><option value="">全部</option></select>'
        );
      } else {
        parts.push(
          '<input id="f-' +
            field.key +
            '" data-filter="' +
            field.key +
            '" type="text" placeholder="' +
            esc(field.placeholder || "") +
            '" value="' +
            esc(state[field.key]) +
            '" />'
        );
      }
      parts.push("</div>");
    });
    parts.push('<button type="button" class="cards-reset" data-role="reset">重置</button>');
    parts.push("</div>");
    return parts.join("");
  }

  /* 命中数留在中栏（列表上方），筛选在左栏 */
  function countHTML() {
    return '<div class="cards-count" data-role="count">共 <strong>0</strong> 张 / 全部 0 张</div>';
  }

  function render(root, options) {
    rootEl = root;
    filterEl = (options && options.filterRoot) || root;
    var listHtml = '<div class="cards-list" data-role="list"><div class="cards-empty">正在载入…</div></div>';
    if (filterEl && filterEl !== root) {
      /* K2：筛选进左栏，中栏只留「命中数 + 列表」 */
      filterEl.innerHTML = filterHTML();
      root.innerHTML = '<div class="cards-mode">' + countHTML() + listHtml + "</div>";
    } else {
      root.innerHTML = '<div class="cards-mode">' + filterHTML() + countHTML() + listHtml + "</div>";
    }
    bindFilters(root, filterEl);
    load();
  }

  function bindFilters(root, filter) {
    var roots = [root];
    if (filter && filter !== root) roots.push(filter);
    roots.forEach(function (el) {
      if (!el || el.getAttribute("data-filters-bound") === "1") return;
      el.setAttribute("data-filters-bound", "1");

      el.addEventListener("change", function (ev) {
        var target = ev.target;
        if (!target || !target.getAttribute) return;
        var key = target.getAttribute("data-filter");
        if (!key) return;
        state[key] = target.value || "";
        if (key !== "cost") applyLocal(); // 下拉改动立即重算
      });

      el.addEventListener("input", function (ev) {
        var target = ev.target;
        if (!target || target.getAttribute("data-filter") !== "cost") return;
        state.cost = target.value || "";
        if (timer) clearTimeout(timer);
        timer = setTimeout(applyLocal, 200); // 费用输入防抖后重算
      });

      el.addEventListener("click", function (ev) {
        var reset = ev.target.closest ? ev.target.closest('[data-role="reset"]') : null;
        if (reset) {
          FIELDS.forEach(function (field) {
            state[field.key] = "";
          });
          queryAll("[data-filter]").forEach(function (input) {
            input.value = "";
          });
          applyLocal();
          return;
        }
        /* 点击主区某张卡：右栏跟着换成该卡的单卡解析（不切模式标签） */
        var row = ev.target.closest ? ev.target.closest('.cards-row[data-id]') : null;
        if (!row || typeof KDIY.selectCard !== "function") return;
        KDIY.selectCard(row.getAttribute("data-id"));
      });

      el.addEventListener("keydown", function (ev) {
        if (ev.key !== "Enter" && ev.key !== " ") return;
        var row = ev.target.closest ? ev.target.closest('.cards-row[data-id]') : null;
        if (!row || typeof KDIY.selectCard !== "function") return;
        ev.preventDefault();
        KDIY.selectCard(row.getAttribute("data-id"));
      });
    });
  }

  /* ---------------- 数据 ---------------- */
  function load() {
    if (!rootEl) return;
    var mySeq = ++seq;
    KDIY.setStatus("载入索引…");
    loadI18n();

    fetchJSON(INDEX_URL)
      .then(function (data) {
        if (mySeq !== seq) return;
        if (!data || !Array.isArray(data.items)) {
          throw new Error("索引缺少 items 数组");
        }
        index = data;
        return Promise.all([fetchVeterans(), fetchPools(), fetchRarities(), fetchUsage()]).then(function () {
          if (mySeq !== seq) return;
          applyLocal();
        });
      })
      .catch(function (err) {
        if (mySeq !== seq) return;
        var list = rootEl.querySelector('[data-role="list"]');
        if (list) {
          list.innerHTML =
            '<div class="cards-error">载入失败：' +
            esc(err && err.message ? err.message : err) +
            "（请先运行 tools/mvp/export_cards_index.py 生成 " +
            esc(INDEX_URL) +
            "）</div>";
        }
        KDIY.setStatus("索引载入失败");
      });
  }

  function applyLocal() {
    if (!rootEl || !index) return;
    syncOptions();
    var items = filtered();
    renderRows(items);
    renderCount(items.length, visibleTotal());
    var src = document.getElementById("right-source");
    if (src) {
      src.textContent =
        INDEX_URL +
        "（gen " +
        (index.gen === undefined ? "-" : index.gen) +
        "，" +
        (index.generated_at || "未知时间") +
        "）";
    }
    KDIY.setStatus("命中 " + items.length + " / " + visibleTotal() + " 张");
    /* 把当前筛选结果交给外壳：① 右栏「结果数/视图/数据源」用真实值；
       ② 外壳 selectCard 需要索引，直接复用这份，不再重复请求。 */
    if (typeof KDIY.setCardsIndex === "function") {
      try { KDIY.setCardsIndex(index); } catch (e) { /* 不阻断列表 */ }
    }
    if (typeof KDIY.setModePayload === "function") {
      try {
        KDIY.setModePayload("cards", {
          items: items,
          total: visibleTotal(),
          name: "卡牌库列表",
          source: INDEX_URL
        });
      } catch (e2) { /* 不阻断列表 */ }
    }
    /* 列表变了，右栏的「结果数/视图/数据源」跟着刷新 */
    if (typeof KDIY.refreshCardsSession === "function") {
      try { KDIY.refreshCardsSession(); } catch (e3) { /* 不阻断列表 */ }
    }
  }

  function syncOptions() {
    if (!rootEl) return;
    FIELDS.forEach(function (field) {
      if (field.type !== "select") return;
      var sel = queryOne("[data-filter='" + field.key + "']");
      if (!sel) return;
      var current = state[field.key] || "";
      var html = ['<option value="">全部</option>'];
      optionValues(field.key).forEach(function (item) {
        html.push(
          '<option value="' +
            esc(item.value) +
            '"' +
            (String(item.value) === String(current) ? " selected" : "") +
            ">" +
            esc(fieldLabel(field.key, item.value)) +
            " (" +
            item.count +
            ")" +
            "</option>"
        );
      });
      sel.innerHTML = html.join("");
      sel.value = current;
    });
  }

  /* 会话/外部调用：设置筛选并立即重算；返回命中数与当前筛选 */
  function applyFilters(patch) {
    if (!patch || typeof patch !== "object") return null;
    ["pool", "set", "type", "nation", "rarity", "cost"].forEach(function (key) {
      if (Object.prototype.hasOwnProperty.call(patch, key)) {
        state[key] = patch[key] === null || patch[key] === undefined ? "" : String(patch[key]);
      }
    });
    if (index) {
      syncOptions();
      applyLocal();
    }
    return {
      count: index ? filtered().length : 0,
      total: index ? visibleTotal() : 0,
      state: { set: state.set, type: state.type, nation: state.nation, cost: state.cost },
      ready: !!index
    };
  }

  function renderCount(hit, total) {
    var box = queryOne('[data-role="count"]');
    if (!box) return;
    box.innerHTML = "共 <strong>" + esc(hit) + "</strong> 张 / 全部 " + esc(total || 0) + " 张";
  }

  function renderRows(items) {
    var list = rootEl.querySelector('[data-role="list"]');
    if (!list) return;
    var head =
      '<div class="cards-row is-head">' +
      "<span>名称</span><span>卡包</span><span>类型</span><span>国家</span>" +
      '<span class="c-cost">费用</span></div>';
    if (!items.length) {
      list.innerHTML =
        head + '<div class="cards-empty">没有符合条件的卡（当前筛选：' + esc(describeFilters()) + "）</div>";
      return;
    }
    var rows = items.map(function (card) {
      return (
        '<div class="cards-row" data-id="' +
        esc(card.id) +
        '" data-role="card-row" tabindex="0" role="button" aria-label="查看 ' +
        esc(card.name || card.id) +
        ' 的单卡解析">' +
        '<span class="c-name">' +
        esc(card.name || card.id) +
        (veteranOf(card) ? ' <span class="vet-badge">老兵</span>' : "") +
        "</span>" +
        '<span class="c-meta">' +
        esc(fieldLabel("set", card.set)) +
        "</span>" +
        '<span class="c-meta">' +
        esc(fieldLabel("type", card.type)) +
        "</span>" +
        '<span class="c-meta">' +
        esc(fieldLabel("nation", card.nation)) +
        "</span>" +
        '<span class="c-cost">' +
        esc(card.cost === null || card.cost === undefined ? "-" : card.cost) +
        "</span>" +
        "</div>"
      );
    });
    list.innerHTML = head + rows.join("");
  }

  function describeFilters() {
    var active = [];
    FIELDS.forEach(function (field) {
      if (state[field.key]) active.push(field.label + "=" + fieldLabel(field.key, state[field.key]));
    });
    return active.length ? active.join("，") : "无";
  }

  KDIY.registerMode("cards", {
    label: "卡牌库",
    render: render,
    destroy: function () {
      if (timer) clearTimeout(timer);
      timer = null;
      /* 保留 rootEl/filterEl：切到单卡/卡组时左栏筛选仍要能改列表 */
      seq++;
    }
  });

  // 供验收/调试直接查询
  KDIY.cardsMode = {
    state: state,
    indexUrl: INDEX_URL,
    i18nUrl: I18N_URL,
    i18n: function () {
      return i18n;
    },
    label: fieldLabel,
    reload: load,
    filtered: filtered,
    applyFilters: applyFilters,
    veteranOf: veteranOf,
    isVeteran: isVetCard,
    rarityOf: rarityOf
  };
})();
