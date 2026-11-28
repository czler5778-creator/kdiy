/* KDIY 外壳：三栏折叠 + 模式注册/切换（只换 #center 内容，不刷新页） */
(function () {
  "use strict";

  /* 无浏览器环境（node shell.js --selftest）只跑 payload 构造自测，不碰 window/document */
  var HEADLESS = typeof window === "undefined";
  var ARGV = typeof process !== "undefined" && process && process.argv ? process.argv.slice(2) : [];
  var SELFTEST = ARGV.indexOf("--selftest") >= 0;
  if (HEADLESS && !SELFTEST) return;

  var KDIY = HEADLESS ? {} : (window.KDIY = window.KDIY || {});
  var modes = Object.create(null);
  var activeMode = null;
  var pendingMode = null;
  var COLLAPSED = "collapsed";

  /* ---------------- 工具 ---------------- */
  function $(sel, root) {
    return (root || document).querySelector(sel);
  }

  function setStatus(text) {
    var el = $("#status");
    if (el) el.textContent = text;
  }

  KDIY.setStatus = setStatus;

  KDIY.fetchJSON = function (url, options) {
    return fetch(url, options || { cache: "no-store" }).then(function (res) {
      if (!res.ok) throw new Error("HTTP " + res.status + " " + url);
      return res.json();
    });
  };

  function modeRoot() {
    return $("#center-content");
  }

  /* K1c：单卡/卡组/DIY 只渲染右栏；卡牌库列表只渲染主区。 */
  function sessionRoot() {
    return $("#right-session");
  }

  /* K2：筛选槽在左栏，中栏只留列表与命中数。 */
  function filterSlot() {
    return $("#filter-slot");
  }

  /* ---------------- 卡片索引 → 真实 payload（SESSION-05） ---------------- */
  /* cards-index.json 形如 { items: [...] }（也接受直接数组）；single / deck / diy
     的卡 id 一律取自 items：不凭字面伪造，也不给 renderSession 传空 cards。 */
  var DEFAULT_INDEX_URLS = ["cards-index.json", "data/cards-index.json", "assets/cards-index.json"];
  var DECK_SIZE = 7;
  var DECK_LAYOUT = [3, 2, 2];
  var cardsIndex = null;
  var cardsIndexPromise = null;
  var cardRoots = null;
  var rootsPromise = null;
  var renderSeq = 0;

  function cardIdOf(item) {
    if (!item || typeof item !== "object") return "";
    var id = item.id != null ? item.id : item.cardId != null ? item.cardId : item.card_id;
    return id == null || id === "" ? "" : String(id).trim();
  }

  function indexItems(index) {
    if (!index) return [];
    var raw = Array.isArray(index) ? index : index.items || index.cards || index.data;
    if (!Array.isArray(raw)) return [];
    var out = [];
    for (var i = 0; i < raw.length; i++) {
      var item = raw[i];
      if (item && typeof item === "object" && cardIdOf(item)) out.push(item);
    }
    return out;
  }

  function pickCard(items, wantedId) {
    if (!items.length) return null;
    var want = wantedId == null ? "" : String(wantedId).trim();
    if (want) {
      for (var i = 0; i < items.length; i++) {
        if (cardIdOf(items[i]) === want) return items[i];
      }
    }
    return items[0];
  }

  function pickDistinct(items, count) {
    var picked = [];
    var used = [];
    for (var i = 0; i < items.length && picked.length < count; i++) {
      var id = cardIdOf(items[i]);
      if (used.indexOf(id) >= 0) continue;
      used.push(id);
      picked.push(items[i]);
    }
    return picked;
  }

  function deckCards(items) {
    var cards = [];
    var picked = pickDistinct(items, DECK_LAYOUT.length);
    for (var i = 0; i < picked.length; i++) {
      cards.push({ id: cardIdOf(picked[i]), count: DECK_LAYOUT[i], card: picked[i] });
    }
    var total = 0;
    for (var j = 0; j < cards.length; j++) total += cards[j].count;
    /* 索引不足 3 张时把剩余张数并到最后一条：总量仍是 7，id 不重复 */
    if (cards.length && total < DECK_SIZE) cards[cards.length - 1].count += DECK_SIZE - total;
    return cards;
  }

  /* 按模式产出真实 cards：single/diy 一张，deck 合计 7 张（默认 3/2/2）；统一补卡文详情 */
  KDIY.buildModeCards = function (name, index, wantedId) {
    var items = indexItems(index);
    if (!items.length) return [];
    if (name === "deck") return deckCards(items).map(withDetail);
    if (name === "single" || name === "diy") {
      var one = pickCard(items, wantedId);
      return one ? [withDetail(one)] : [];
    }
    return [];
  };

  KDIY.needsCards = function (name) {
    return name === "single" || name === "deck" || name === "diy";
  };

  KDIY.getCardsIndex = function () {
    return cardsIndex;
  };

  /* 预置索引（离线/自测用）；无效索引不覆盖已有 */
  KDIY.setCardsIndex = function (index) {
    if (!indexItems(index).length) return null;
    cardsIndex = index;
    cardsIndexPromise = null;
    return cardsIndex;
  };

  KDIY.setCardsIndexUrl = function (url) {
    KDIY.cardsIndexUrl = typeof url === "string" && url ? url : null;
    return KDIY.cardsIndexUrl;
  };

  /* ---------------- K2：卡文详情（desktop/data/cards-detail.json，只读） ---------------- */
  var cardsDetail = null;
  var detailPromise = null;
  var DETAIL_URLS = ["data/cards-detail.json", "cards-detail.json"];

  function detailOf(id) {
    if (!cardsDetail || !cardsDetail.items) return null;
    return cardsDetail.items[id] || null;
  }

  /* 索引只带 6 个字段；详情补 attack/defense/text/keywords/source，缺失保持原样。 */
  function withDetail(item) {
    if (!item) return item;
    var extra = detailOf(cardIdOf(item));
    if (!extra) return item;
    var merged = {};
    for (var key in item) {
      if (Object.prototype.hasOwnProperty.call(item, key)) merged[key] = item[key];
    }
    ["attack", "defense", "text", "keywords", "source", "rarity", "operation_cost"]
      .forEach(function (field) {
        if (extra[field] !== undefined && extra[field] !== null
            && merged[field] === undefined) {
          merged[field] = extra[field];
        }
      });
    return merged;
  }

  KDIY.getCardDetail = detailOf;

  /* mode_session 的 type/nation/set 映射来自 data/i18n.json；先加载再交给它，
     否则首屏那几个字段会显示「未知」。 */
  var i18nDict = null;
  var i18nPromise = null;

  function loadKdiyI18n() {
    if (HEADLESS || typeof KDIY.fetchJSON !== "function") return Promise.resolve(null);
    if (i18nPromise) return i18nPromise;
    i18nPromise = KDIY.fetchJSON("data/i18n.json").then(
      function (data) {
        if (data && typeof data === "object") i18nDict = data;
        return i18nDict;
      },
      function () { return null; }
    );
    return i18nPromise;
  }

  KDIY.loadI18n = loadKdiyI18n;
  KDIY.getI18n = function () { return i18nDict; };

  function loadCardsDetail() {
    if (HEADLESS || typeof KDIY.fetchJSON !== "function") return Promise.resolve(null);
    if (detailPromise) return detailPromise;
    detailPromise = new Promise(function (resolve) {
      var queue = DETAIL_URLS.slice();
      function next() {
        var url = queue.shift();
        if (!url) { resolve(null); return; }
        KDIY.fetchJSON(url).then(
          function (data) {
            if (data && data.items && typeof data.items === "object") {
              cardsDetail = data;
              resolve(data);
            } else {
              next();
            }
          },
          function () { next(); }
        );
      }
      next();
    });
    return detailPromise;
  }

  KDIY.loadCardsDetail = loadCardsDetail;

  function indexUrls() {
    if (typeof KDIY.cardsIndexUrl === "string" && KDIY.cardsIndexUrl) return [KDIY.cardsIndexUrl];
    if (!HEADLESS && typeof window.CARDS_INDEX_URL === "string" && window.CARDS_INDEX_URL) {
      return [window.CARDS_INDEX_URL];
    }
    return DEFAULT_INDEX_URLS.slice();
  }

  function loadCardsIndex() {
    if (indexItems(cardsIndex).length) return Promise.resolve(cardsIndex);
    if (cardsIndexPromise) return cardsIndexPromise;
    var urls = indexUrls();
    cardsIndexPromise = new Promise(function (resolve, reject) {
      var at = 0;
      function next() {
        if (at >= urls.length) {
          cardsIndexPromise = null;
          reject(new Error("拿不到可用的 cards-index.json（试过 " + urls.join(" / ") + "），不用空 cards 渲染"));
          return;
        }
        var url = urls[at++];
        KDIY.fetchJSON(url).then(
          function (data) {
            if (!indexItems(data).length) {
              next();
              return;
            }
            cardsIndex = data;
            /* K2：索引到手后再补详情（卡文/关键词/攻防）与 i18n 映射；
               详情缺失不阻断列表，单卡那几段会如实显示「未知」，不编造。 */
            loadCardsDetail()
              .then(function () { return loadKdiyI18n(); }, function () { return loadKdiyI18n(); })
              .then(function () { resolve(data); }, function () { resolve(data); });
          },
          function () {
            next();
          }
        );
      }
      next();
    });
    return cardsIndexPromise;
  }

  KDIY.loadCardsIndex = loadCardsIndex;

  /* ---------------- 三栏折叠 ---------------- */
  function columns() {
    return ["left", "center", "right"];
  }

  KDIY.isCollapsed = function (id) {
    var el = document.getElementById(id);
    return !!(el && el.classList.contains(COLLAPSED));
  };

  KDIY.toggleColumn = function (id, force) {
    var el = document.getElementById(id);
    if (!el) return false;
    var next = typeof force === "boolean" ? force : !el.classList.contains(COLLAPSED);
    el.classList.toggle(COLLAPSED, next);
    var btn = el.querySelector("[data-toggle='" + id + "']");
    if (btn) {
      btn.setAttribute("aria-expanded", next ? "false" : "true");
      btn.setAttribute("aria-label", (next ? "展开" : "折叠") + id + " 栏");
      btn.title = btn.getAttribute("aria-label");
    }
    if (id === "center" && next === false) {
      // 展开主区后让内部列表重新计算高度
      window.dispatchEvent(new Event("kdi:layout"));
    }
    return next;
  };

  function bindCollapse() {
    document.addEventListener("click", function (ev) {
      var btn = ev.target.closest ? ev.target.closest("[data-toggle]") : null;
      if (!btn) return;
      ev.preventDefault();
      KDIY.toggleColumn(btn.getAttribute("data-toggle"));
    });

    document.addEventListener("keydown", function (ev) {
      if (!ev.altKey) return;
      var map = { "1": "left", "2": "center", "3": "right" };
      var id = map[ev.key];
      if (id) {
        ev.preventDefault();
        KDIY.toggleColumn(id);
      }
    });
  }

  /* ---------------- 模式注册与切换 ---------------- */
  KDIY.registerMode = function (name, def) {
    if (!name || !def) {
      throw new Error("registerMode 需要 (name, def)：" + name);
    }
    modes[name] = def;
    var btn = document.querySelector("#mode-switch [data-mode='" + name + "']");
    if (btn && def.label) btn.textContent = def.label;
    if (pendingMode === name || activeMode === name) {
      // 脚本比外壳晚到时补渲染，同样不刷新页
      renderMode(name);
    }
    return modes[name];
  };

  KDIY.getMode = function (name) {
    return modes[name] || null;
  };

  KDIY.getActiveMode = function () {
    return activeMode;
  };

  KDIY.modeNames = function () {
    return Object.keys(modes);
  };

  function markButtons(name) {
    var buttons = document.querySelectorAll("#mode-switch [data-mode]");
    for (var i = 0; i < buttons.length; i++) {
      buttons[i].classList.toggle("is-active", buttons[i].getAttribute("data-mode") === name);
    }
  }

  /* ---------------- ModeSession.renderSession 统一入口 ---------------- */
  /* cards / single / deck / diy 四模式都走 mode_session.js 导出的
     ModeSession.renderSession({ mode, payload })；外壳只负责挂载与状态。 */
  var LABELS = { cards: "卡片", single: "单卡", deck: "卡组", diy: "DIY" };
  var modeSession = null;
  var modePayloads = Object.create(null);
  var parsedDeck = null; // 卡组模式：用户解析出来的卡组（未解析时为 null）
  var selectedCardId = null; // 当前选中的单卡（卡牌库点行 / 会话说「看 X」/ 卡图点击）

  function resolveModeSession() {
    if (modeSession) return modeSession;
    if (window.ModeSession && typeof window.ModeSession.renderSession === "function") {
      modeSession = window.ModeSession;
    } else if (KDIY.ModeSession && typeof KDIY.ModeSession.renderSession === "function") {
      modeSession = KDIY.ModeSession;
    }
    return modeSession;
  }

  /* 模式脚本晚到时可显式注入，并补渲染等待中的模式 */
  KDIY.setModeSession = function (session) {
    modeSession = session && typeof session.renderSession === "function" ? session : null;
    if (modeSession && pendingMode) renderMode(pendingMode);
    return modeSession;
  };

  /* 外部可预置 payload（如 cardId / deckId），切换模式时随 mode 一起传入 */
  KDIY.setModePayload = function (name, data) {
    if (name) modePayloads[name] = data || null;
    /* 允许顺带指定索引地址（不进入 payload 本体） */
    if (data && typeof data.indexUrl === "string" && data.indexUrl) KDIY.setCardsIndexUrl(data.indexUrl);
    return modePayloads[name] || null;
  };

  KDIY.getModePayload = function (name) {
    return modePayloads[name] || null;
  };

  function veteranPayloadFor(cardId) {
    var key = String(cardId || "").trim();
    if (!key || !KDIY.cardsMode || typeof KDIY.cardsMode.veteranOf !== "function") return null;
    var vetId = KDIY.cardsMode.veteranOf(key);
    if (!vetId) return null;
    var cards = KDIY.buildModeCards("single", cardsIndex, vetId);
    return { id: vetId, card: cards[0] || null };
  }

  function buildPayload(name) {
    var payload = { mode: name };
    var extra = modePayloads[name];
    if (extra) {
      for (var key in extra) {
        if (Object.prototype.hasOwnProperty.call(extra, key) && key !== "indexUrl") payload[key] = extra[key];
      }
    }

    /* single / deck / diy：cards 一律是 cards-index.json 里的真实卡；已有非空 cards 不覆盖 */
    if (KDIY.needsCards(name) && !(Array.isArray(payload.cards) && payload.cards.length)) {
      var wanted = payload.cardId != null ? payload.cardId : payload.id != null ? payload.id : payload.deckId;
      var cards = KDIY.buildModeCards(name, cardsIndex, name === "deck" ? null : wanted);
      if (cards.length) {
        payload.cards = cards;
        if (name === "deck") {
          var total = 0;
          for (var i = 0; i < cards.length; i++) total += cards[i].count;
          payload.totalCards = total;
        } else {
          payload.card = cards[0];
          payload.cardId = cardIdOf(cards[0]);
          if (name === "single") {
            var vet = veteranPayloadFor(payload.cardId);
            if (vet) payload.veteran = vet;
          }
        }
      }
    }

    payload.root = HEADLESS ? null : (name === "cards" ? modeRoot() : (sessionRoot() || modeRoot()));
    payload.setStatus = HEADLESS ? function () {} : setStatus;
    payload.KDIY = KDIY;
    return payload;
  }

  /* renderSession 返回值兼容：HTML 字符串 / DOM 节点 / { html } / { el } / Promise；
     返回空值视为渲染器已自行写入 DOM。 */
  function mountResult(root, result) {
    if (!result) return;
    if (typeof result === "string") {
      root.innerHTML = result;
      return;
    }
    if (result.nodeType === 1) {
      root.innerHTML = "";
      root.appendChild(result);
      return;
    }
    if (typeof result.html === "string") {
      root.innerHTML = result.html;
      return;
    }
    var el = result.el;
    if (el && el.nodeType === 1) {
      root.innerHTML = "";
      root.appendChild(el);
    }
  }

  function renderError(root, name, err) {
    var msg = String(err && err.message ? err.message : err);
    root.innerHTML = '<div class="cards-error">渲染失败：' + msg + "</div>";
    setStatus("模式 " + name + " 渲染失败");
  }

  KDIY.hasPresetCards = function (name) {
    var extra = modePayloads[name];
    return !!(extra && Array.isArray(extra.cards) && extra.cards.length);
  };

  /* 中栏分页：会话 / 卡图；卡图页承载卡组解析面板与卡图墙 */
  function workspaceRoot() {
    return document.getElementById("center-workspace");
  }

  function setCenterTab(name) {
    var tab = name === "gallery" ? "gallery" : "chat";
    var chat = document.getElementById("chat-pane");
    var ws = workspaceRoot();
    var tabs = document.querySelectorAll("#center-tabs .center-tab");
    for (var i = 0; i < tabs.length; i++) {
      var on = tabs[i].getAttribute("data-tab") === tab;
      tabs[i].classList.toggle("is-active", on);
      tabs[i].setAttribute("aria-selected", on ? "true" : "false");
    }
    if (chat) chat.style.display = tab === "chat" ? "" : "none";
    if (ws) ws.hidden = tab !== "gallery";
    return tab;
  }

  function bindCenterTabs() {
    var bar = document.getElementById("center-tabs");
    if (!bar || bar.getAttribute("data-bound") === "1") return;
    bar.setAttribute("data-bound", "1");
    bar.addEventListener("click", function (ev) {
      var tab = ev.target.closest ? ev.target.closest(".center-tab[data-tab]") : null;
      if (!tab) return;
      setCenterTab(tab.getAttribute("data-tab"));
    });
  }

  /* 左栏按模式切换：卡牌库（筛选+全库列表） / 卡组（这套牌清单+卡图） */
  function setLeftPanel(name) {
    var lib = document.getElementById("library-left");
    var deck = document.getElementById("deck-left");
    var isDeck = name === "deck" || name === "deck_review" || name === "deck_build";
    if (lib) lib.hidden = isDeck;
    if (deck) deck.hidden = !isDeck;
    var title = document.querySelector("#left .col-title");
    if (title) title.textContent = isDeck ? "左栏：卡组控制台" : "左栏：筛选 / 卡牌库";
  }

  function loadCardRoots() {
    if (HEADLESS || typeof KDIY.fetchJSON !== "function") return Promise.resolve(null);
    if (rootsPromise) return rootsPromise;
    rootsPromise = KDIY.fetchJSON("data/cards-roots.json").then(
      function (data) {
        cardRoots = (data && data.items) || {};
        return cardRoots;
      },
      function () { cardRoots = {}; return cardRoots; }
    );
    return rootsPromise;
  }

  KDIY.getCardRoot = function (cardId) {
    var id = String(cardId || "");
    var row = cardRoots && cardRoots[id];
    return (row && row.root) || id;
  };

  loadCardRoots();

  /* 卡牌库模式会先把索引交给外壳（不带详情/i18n）；会话模式渲染前补齐缺的那几份。 */
  function prepareCardData() {
    var tasks = [];
    if (!indexItems(cardsIndex).length) tasks.push(loadCardsIndex());
    tasks.push(loadCardsDetail(), loadKdiyI18n(), loadCardRoots());
    return Promise.all(tasks);
  }

  function renderMode(name) {
    var root = modeRoot();
    if (!root) return false;
    setCenterTab(name === "single" ? "gallery" : "chat");
    setLeftPanel(name);
    var centerTabs = document.getElementById("center-tabs");
    if (centerTabs) centerTabs.hidden = name === "deck" || name === "diy";
    var galleryTab = document.getElementById("tab-gallery");
    if (galleryTab && name !== "deck_review" && name !== "deck_build") galleryTab.textContent = "卡图";
    /* 单卡模式跟随“当前选中卡”：左栏点行 / 会话看卡 / 卡图点击都落到同一个 selectedCardId */
    if (name === "single" && selectedCardId) {
      KDIY.setModePayload("single", { cardId: selectedCardId });
    }

    var seq = ++renderSeq;
    var missingData = !indexItems(cardsIndex).length || !cardsDetail || !i18nDict;
    if (KDIY.needsCards(name) && !KDIY.hasPresetCards(name) && missingData) {
      /* 先拿到真实卡索引/详情/i18n 再渲染；等待期间切了模式就丢弃这次结果 */
      setStatus("加载卡片资料…");
      prepareCardData().then(
        function () {
          if (seq === renderSeq) renderMode(name);
        },
        function (err) {
          if (seq === renderSeq) renderError(root, name, err);
        }
      );
      return true;
    }

    if (activeMode && modes[activeMode] && typeof modes[activeMode].destroy === "function") {
      try {
        modes[activeMode].destroy(root);
      } catch (err) {
        /* 清理失败不影响切换 */
      }
    }

    activeMode = name;
    pendingMode = null;
    document.body.setAttribute("data-active-mode", name);
    markButtons(name);

    var centerTitle = document.querySelector("#center .col-title");
    if (centerTitle) {
      centerTitle.textContent = name === "deck" ? "主区：卡组"
        : name === "deck_review" ? "主区：卡组评审与优化"
        : name === "deck_build" ? "主区：智能组建卡组"
        : name === "diy" ? "主区：DIY 制作 / 评审" : "主区：会话";
    }

    var rightMode = $("#right-mode");
    if (rightMode) rightMode.textContent = name;

    var def = modes[name];
    var label = (def && def.label) || LABELS[name] || name;
    var modeLabel = $("#mode-label");
    if (modeLabel) modeLabel.textContent = (name === "deck" || name === "deck_review"
      || name === "deck_build" || name === "diy") ? "" : label;

    if ((name === "deck_review" || name === "deck_build") && KDIY.DeckPages) {
      try {
        KDIY.DeckPages.render(name);
        setCenterTab("chat");
        setStatus(name === "deck_review" ? "卡组评审与优化" : "智能组建卡组");
        return true;
      } catch (deckPageErr) {
        renderError(root, name, deckPageErr);
        return false;
      }
    }

    if (name === "cards") {
      var cr = (window.ModeCards && window.ModeCards.render)
        || (KDIY.ModeCards && KDIY.ModeCards.render)
        || (def && def.render);
      if (typeof cr === "function") {
        root.innerHTML = "";
        try {
          /* K2：筛选槽在左栏；中栏只留列表与命中数 */
          var o = cr(root, { filterRoot: filterSlot() });
          if (o && typeof o.then === "function") {
            o.then(null, function (e) { renderError(root, name, e); });
          }
          setStatus(label);
          /* 右栏会话照旧更新（只写右栏），避免留着「正在生成会话…」占位 */
          var cardsSession = resolveModeSession();
          if (cardsSession) {
            if (typeof cardsSession.setCardsIndex === "function" && indexItems(cardsIndex).length) {
              try { cardsSession.setCardsIndex(indexItems(cardsIndex)); } catch (e3) { /* 不阻断 */ }
            }
            if (typeof cardsSession.setI18n === "function" && i18nDict) {
              try { cardsSession.setI18n(i18nDict); } catch (e4) { /* 不阻断 */ }
            }
            try {
              cardsSession.renderSession({ mode: "cards", payload: buildPayload("cards") });
            } catch (e5) { /* 右栏失败不影响列表 */ }
          }
          return true;
        } catch (e2) {
          renderError(root, name, e2);
          return false;
        }
      }
      /* 缺 mode_cards.render：回落会话右栏，并在状态栏写明原因（不静默） */
      setStatus("缺 mode_cards.render，卡牌库回落到会话右栏");
    }

    /* 卡组模式：中栏是解析面板，右栏是 7 段分析（未解析先给提示） */
    if (name === "deck") {
      var deckDef = modes.deck;
      var deckRenderer = (window.ModeDeck && window.ModeDeck.render)
        || (KDIY.ModeDeck && KDIY.ModeDeck.render) || (deckDef && deckDef.render);
      var deckWs = document.getElementById("deck-left") || root;
      deckWs.innerHTML = "";
      if (typeof deckRenderer === "function") {
        try {
          deckRenderer(deckWs, { parsed: parsedDeck });
        } catch (deckErr) {
          renderError(deckWs, name, deckErr);
          return false;
        }
      }
      setStatus("卡组：粘贴卡表后点「解析卡组」");
      var deckSession = resolveModeSession();
      if (deckSession) {
        if (typeof deckSession.setCardsIndex === "function" && indexItems(cardsIndex).length) {
          try { deckSession.setCardsIndex(indexItems(cardsIndex)); } catch (e6) { /* 不阻断 */ }
        }
        if (typeof deckSession.setI18n === "function" && i18nDict) {
          try { deckSession.setI18n(i18nDict); } catch (e7) { /* 不阻断 */ }
        }
      }
      if (parsedDeck && parsedDeck.deck && parsedDeck.deck.cards && parsedDeck.deck.cards.length) {
        KDIY.showDeck(parsedDeck);
      } else {
        var deckRight = sessionRoot();
        if (deckRight) {
          deckRight.innerHTML = '<p class="muted">粘贴卡组代码或卡表，点「解析卡组」后这里显示 7 段分析（当前对象 / 关键数据 / 规则与关键词 / 校验结果 / 已知缺口 / 改进建议）。</p>';
        }
      }
      return true;
    }

    /* DIY：整页复用旧版制作/评审（diy.html + diy.js + /api/diy/*），全宽 iframe */
    if (name === "diy") {
      var diyWs = workspaceRoot();
      if (diyWs) {
        diyWs.hidden = false;
        diyWs.innerHTML = '<iframe class="diy-frame" src="/diy" title="DIY 制作与评审"></iframe>';
      }
      setCenterTab("gallery");
      setStatus("DIY：旧版制作 / 评审");
      return true;
    }

    var session = resolveModeSession();
    if (!session) {
      // 没有替代渲染器：只等脚本到位，不写占位内容
      pendingMode = name;
      setStatus("模式 " + label + " 等待 ModeSession…");
      return false;
    }

    /* K1c：single / deck / diy 只渲染右栏；renderSession 自己挂载，绝不写进中栏 */
    /* K1c：mode_session 有自己的索引句柄，必须把同一份索引交给它，
       否则单卡/卡组会判「cards-index.json 未命中」，类型/国家也会显示未知。 */
    if (typeof session.setCardsIndex === "function" && indexItems(cardsIndex).length) {
      try { session.setCardsIndex(indexItems(cardsIndex)); } catch (e) { /* 索引注入失败不阻断渲染 */ }
    }
    if (typeof session.setI18n === "function" && i18nDict) {
      try { session.setI18n(i18nDict); } catch (e2) { /* i18n 注入失败不阻断渲染 */ }
    }
    var result;
    try {
      result = session.renderSession({ mode: name, payload: buildPayload(name) });
    } catch (err) {
      renderError(root, name, err);
      return false;
    }

    if (result && typeof result.then === "function") {
      var view = name;
      result.then(
        function () {
          if (activeMode === view) setStatus("模式：" + label);
        },
        function (err) {
          if (activeMode === view) renderError(root, view, err);
        }
      );
      setStatus("模式：" + label);
      return true;
    }

    if (name === "single" && KDIY.Gallery) {
      var wsSingle = workspaceRoot();
      if (wsSingle) {
        wsSingle.innerHTML = '<div id="gallery-single" class="gallery-single-wrap"></div>';
        var singlePayload = buildPayload("single");
        var singleId = selectedCardId
          || singlePayload.cardId
          || (singlePayload.card && singlePayload.card.id) || "";
        if (singleId) {
          if (singlePayload.veteran && singlePayload.veteran.card
              && typeof KDIY.Gallery.renderVeteranCard === "function") {
            KDIY.Gallery.renderVeteranCard(wsSingle, singlePayload.card,
              singlePayload.veteran.card);
          } else {
            KDIY.Gallery.renderCard(wsSingle, singleId,
              (singlePayload.card && singlePayload.card.name) || singleId);
          }
        }
      }
    }

    var centerEl = document.getElementById("center-content");
    if (centerEl) centerEl.setAttribute("data-mode", name);
    if (result && result.mounted === false) {
      setStatus("模式 " + label + "：缺右栏容器 #right-session");
      return false;
    }
    setStatus("模式：" + label + (result && result.sectionCount ? " · " + result.sectionCount + " 段" : ""));
    return true;
  }

  KDIY.switchMode = function (name) {
    if (!name || name === activeMode) return !!modes[name];
    return renderMode(name);
  };

  /* 卡组模式：解析结果写右栏 7 段；中栏面板由 mode_deck.js 负责 */
  KDIY.showDeck = function (payload) {
    if (!payload || !payload.deck) return false;
    parsedDeck = payload;
    var session = resolveModeSession();
    if (!session) {
      setStatus("缺 mode_session.js，卡组无法显示分析");
      return false;
    }
    if (typeof session.setCardsIndex === "function" && indexItems(cardsIndex).length) {
      try { session.setCardsIndex(indexItems(cardsIndex)); } catch (e) { /* 不阻断 */ }
    }
    if (typeof session.setI18n === "function" && i18nDict) {
      try { session.setI18n(i18nDict); } catch (e2) { /* 不阻断 */ }
    }
    try {
      session.renderSession({ mode: "deck", payload: payload });
    } catch (err) {
      setStatus("卡组渲染失败：" + (err && err.message ? err.message : err));
      return false;
    }
    var deck = payload.deck || {};
    var kinds = Array.isArray(deck.cards) ? deck.cards.length : 0;
    setStatus("卡组：" + (deck.name || "导入卡组") + " · " + kinds + " 种 / "
      + (payload.totalCards || 0) + " 张");
    return true;
  };

  KDIY.getSelectedCard = function () {
    return selectedCardId;
  };

  KDIY.setSelectedCard = function (id) {
    var key = String(id === null || id === undefined ? "" : id).trim();
    selectedCardId = key || null;
    return selectedCardId;
  };

  KDIY.getParsedDeck = function () {
    return parsedDeck;
  };

  /* K5：点击主区某张卡 → 右栏换成该卡的单卡解析（模式标签不变，不打断浏览） */
  function paintSelectedCard(key) {
    /* 衍生卡不能作为主卡：选到衍生卡时回溯到可独立存在的根卡 */
    var rootKey = (typeof KDIY.getCardRoot === "function") ? KDIY.getCardRoot(key) : key;
    if (rootKey) key = rootKey;
    selectedCardId = key;
    var session = resolveModeSession();
    if (!session) { setStatus("缺 mode_session.js，选卡无法显示解析"); return false; }
    if (!indexItems(cardsIndex).length) { setStatus("索引未加载，选卡稍后再试"); return false; }
    if (typeof session.setCardsIndex === "function") {
      try { session.setCardsIndex(indexItems(cardsIndex)); } catch (e) { /* 不阻断 */ }
    }
    if (typeof session.setI18n === "function" && i18nDict) {
      try { session.setI18n(i18nDict); } catch (e2) { /* 不阻断 */ }
    }
    var payload = buildPayload("single");
    payload.cardId = key;
    payload.cards = KDIY.buildModeCards("single", cardsIndex, key);
    payload.card = payload.cards[0] || null;
    payload.veteran = veteranPayloadFor(key);
    var reviewed = false;
    if (activeMode !== "deck" && KDIY.Review && typeof KDIY.Review.show === "function") {
      KDIY.Review.show(key);
      reviewed = true;
    }
    if (!reviewed) {
      try {
        session.renderSession({ mode: "single", payload: payload });
      } catch (err) {
        setStatus("选卡渲染失败：" + (err && err.message ? err.message : err));
        return false;
      }
    }
    var rows = document.querySelectorAll("#center-content .cards-row[data-id]");
    for (var i = 0; i < rows.length; i++) {
      rows[i].classList.toggle("is-selected", rows[i].getAttribute("data-id") === key);
    }
    var label = (payload.card && payload.card.name) || key;
    setStatus("已选卡：" + label + "（右栏为单卡解析）");
    /* 卡牌库即单卡：点卡后中栏「卡图」显示这张卡（老兵则两张），右栏同一份分析 */
    if (activeMode !== "deck" && KDIY.Gallery) {
      var wsCard = workspaceRoot();
      if (wsCard) {
        wsCard.innerHTML = '<div id="gallery-single" class="gallery-single-wrap"></div>';
        if (payload.veteran && payload.veteran.card
            && typeof KDIY.Gallery.renderVeteranCard === "function") {
          KDIY.Gallery.renderVeteranCard(wsCard, payload.card, payload.veteran.card);
        } else {
          KDIY.Gallery.renderCard(wsCard, key, label);
        }
        setCenterTab("gallery");
        if (wsCard.parentElement) wsCard.parentElement.scrollTop = 0;
      }
    }
    return true;
  }

  KDIY.selectCard = function (id) {
    var key = String(id === null || id === undefined ? "" : id).trim();
    if (!key) return false;
    if (indexItems(cardsIndex).length && i18nDict && cardsDetail) return paintSelectedCard(key);
    /* 卡牌库模式的索引/详情/i18n 由 mode_cards 自己拉；外壳缺哪份就补哪份，再渲染 */
    setStatus("加载卡牌资料…");
    var prep = indexItems(cardsIndex).length ? Promise.resolve() : loadCardsIndex();
    prep.then(function () {
      return Promise.all([loadCardsDetail(), loadKdiyI18n()]);
    }).then(
      function () { paintSelectedCard(key); },
      function (err) {
        setStatus("选卡失败：资料加载失败（" + (err && err.message ? err.message : err) + "）");
      }
    );
    return true;
  };

  /* 卡牌库列表变化后（筛选/首次加载）：右栏是「具体信息」，未选卡时只给列表摘要，
     不把「缺 id/缺类型/缺卡面文本」这类单卡缺口套到列表上。 */
  KDIY.refreshCardsSession = function () {
    if (activeMode !== "cards") return false;
    var right = sessionRoot();
    if (!right) return false;
    var extra = modePayloads.cards || {};
    var hit = Array.isArray(extra.items) ? extra.items.length : 0;
    var total = extra.total || 0;
    var source = escapeText(extra.source || "");
    right.innerHTML =
      '<div class="sess" data-mode="cards" data-sections="1">' +
      '<section class="sess-sec" data-sec="summary">' +
      '<h2 class="sess-title">1. 卡牌库列表</h2>' +
      '<ul class="sess-lines">' +
      "<li>结果数：" + hit + " / 全部 " + total + "</li>" +
      "<li>当前视图：卡牌库列表</li>" +
      "<li>数据源：" + source + "</li>" +
      "</ul>" +
      '<p class="sess-basis">点一张卡，或对会话说「看 &lt;卡名&gt;」，这里显示它的具体信息</p>' +
      "</section></div>";
    return true;
  };

  function escapeText(value) {
    return String(value === null || value === undefined ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function bindModes() {
    document.addEventListener("click", function (ev) {
      var btn = ev.target.closest ? ev.target.closest("#mode-switch [data-mode]") : null;
      if (!btn) return;
      ev.preventDefault();
      KDIY.switchMode(btn.getAttribute("data-mode"));
    });

    // 键盘 ←/→ 在模式间切换
    document.addEventListener("keydown", function (ev) {
      if (!ev.altKey || (ev.key !== "ArrowLeft" && ev.key !== "ArrowRight")) return;
      var order = ["cards", "deck", "diy"];
      var idx = order.indexOf(activeMode);
      if (idx < 0) return;
      ev.preventDefault();
      var next = order[(idx + (ev.key === "ArrowRight" ? 1 : -1) + order.length) % order.length];
      KDIY.switchMode(next);
    });
  }

  /* ---------------- 明暗主题（按钮 + localStorage 记忆） ---------------- */
  var THEME_KEY = "kdy-theme";

  function isTheme(v) {
    return v === "light" || v === "dark";
  }

  function readTheme() {
    try {
      var v = window.localStorage.getItem(THEME_KEY);
      return isTheme(v) ? v : null;
    } catch (err) {
      return null;
    }
  }

  function writeTheme(v) {
    try {
      window.localStorage.setItem(THEME_KEY, v);
      return true;
    } catch (err) {
      return false;
    }
  }

  function systemTheme() {
    var mq = window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null;
    return mq && mq.matches ? "dark" : "light";
  }

  /* state: "light" | "dark"；初始值取自 localStorage，无记录则跟随 prefers-color-scheme */
  var THEME_LABEL = { light: "浅色", dark: "深色" };

  function resolveTheme() {
    return readTheme() || systemTheme();
  }

  function applyTheme(state, persist) {
    var next = isTheme(state) ? state : systemTheme();
    document.documentElement.setAttribute("data-theme", next);

    var label = THEME_LABEL[next];
    var other = THEME_LABEL[next === "dark" ? "light" : "dark"];
    var btn = $("#theme-toggle");
    if (btn) {
      btn.setAttribute("data-theme-state", next);
      btn.setAttribute("aria-pressed", next === "dark" ? "true" : "false");
      btn.setAttribute("aria-label", "当前" + label + "主题，点击切换到" + other + "主题");
      btn.title = btn.getAttribute("aria-label");
      btn.textContent = label;
    }
    if (persist) writeTheme(next);
    return next;
  }

  KDIY.getTheme = function () {
    var v = document.documentElement.getAttribute("data-theme");
    return isTheme(v) ? v : systemTheme();
  };

  KDIY.setTheme = function (state, persist) {
    return applyTheme(state, persist !== false);
  };

  function toggleTheme() {
    // 只在 light/dark 之间切换并记住；不刷新页面，不动三栏与模式
    return applyTheme(KDIY.getTheme() === "dark" ? "light" : "dark", true);
  }

  KDIY.toggleTheme = toggleTheme;

  function bindTheme() {
    // 首屏：localStorage 优先，否则跟随 prefers-color-scheme
    applyTheme(resolveTheme(), false);

    var btn = $("#theme-toggle");
    if (btn && btn.getAttribute("data-theme-bound") !== "1") {
      btn.setAttribute("data-theme-bound", "1");
      btn.addEventListener("click", function (ev) {
        ev.preventDefault();
        toggleTheme();
      });
      // 键盘可切换（Enter/Space 由 button 原生处理；这里不加额外快捷键以免抢焦点）
    }

    // 未记住偏好时，系统主题变化直接同步按钮与配色
    if (window.matchMedia) {
      var mq = window.matchMedia("(prefers-color-scheme: dark)");
      var onChange = function () {
        if (!readTheme()) applyTheme(systemTheme(), false);
      };
      if (mq.addEventListener) mq.addEventListener("change", onChange);
      else if (mq.addListener) mq.addListener(onChange);
    }
  }

  /* ---------------- 初始化 ---------------- */
  function init() {
    bindCollapse();
    bindModes();
    bindTheme();
    bindCenterTabs();

    // 四模式统一由 ModeSession.renderSession 渲染；这里只给按钮标签兜底，
    // 不注册替代渲染器（模式脚本晚到时由 setModeSession / load 事件补渲染）。
    ["single", "deck", "diy"].forEach(function (name) {
      if (!modes[name]) KDIY.registerMode(name, { label: LABELS[name] });
    });

    // 模式脚本比外壳晚到：页面 load 后再补一次，避免切了没内容
    window.addEventListener("load", function () {
      if (pendingMode) renderMode(pendingMode);
    });

    var initial = document.body.getAttribute("data-active-mode") || "cards";
    columns().forEach(function (id) {
      var el = document.getElementById(id);
      if (el) el.setAttribute("data-col", id);
    });
    renderMode(initial);
  }

  /* ---------------- node --selftest：payload 构造自测（不需浏览器） ---------------- */
  function runSelftest() {
    var problems = [];
    function check(ok, msg) {
      if (!ok) problems.push(msg);
    }

    var index = {
      items: [
        { id: "kards-001", name: "步兵" },
        { id: "kards-002", name: "火炮" },
        { id: "kards-003", name: "坦克" },
        { id: "kards-004", name: "战机" }
      ]
    };
    var known = indexItems(index).map(cardIdOf);
    KDIY.setCardsIndex(index);

    var single = buildPayload("single");
    check(Array.isArray(single.cards) && single.cards.length === 1, "single.cards 应为 1 张真实卡");
    check(!!(single.cards[0] && known.indexOf(cardIdOf(single.cards[0])) >= 0), "single 卡 id 必须来自索引 items");
    check(!!(single.card && cardIdOf(single.card) === cardIdOf(single.cards[0])), "single.card 应是同一张索引卡");
    check(!!single.cardId, "single 必须带 cardId");

    var diy = buildPayload("diy");
    check(Array.isArray(diy.cards) && diy.cards.length === 1, "diy.cards 应为 1 张真实卡");
    check(!!(diy.cards[0] && known.indexOf(cardIdOf(diy.cards[0])) >= 0), "diy 卡 id 必须来自索引 items");

    var deck = buildPayload("deck");
    var total = 0;
    var ids = [];
    for (var i = 0; i < deck.cards.length; i++) {
      var c = deck.cards[i];
      check(!!(c && typeof c.id === "string" && c.id), "deck 元素必须含 id");
      check(!!(c && typeof c.count === "number" && c.count > 0), "deck 元素必须含 count");
      check(!!(c && known.indexOf(c.id) >= 0), "deck 卡 id 必须来自索引 items");
      total += (c && c.count) || 0;
      ids.push(c && c.id);
    }
    check(deck.cards.length === 3 && total === DECK_SIZE, "deck 应为 3 条共 7 张，实际 " + deck.cards.length + " 条 " + total + " 张");
    check(
      deck.cards.length === 3 && deck.cards[0].count === 3 && deck.cards[1].count === 2 && deck.cards[2].count === 2,
      "deck 默认应按 3/2/2 分配"
    );

    /* 索引只有 1 张：仍非空、总量 7、id 不重复 */
    KDIY.setCardsIndex({ items: [{ id: "only-card" }] });
    var tiny = buildPayload("deck");
    var tinyTotal = 0;
    for (var j = 0; j < tiny.cards.length; j++) tinyTotal += tiny.cards[j].count;
    check(tiny.cards.length === 1 && tinyTotal === DECK_SIZE && tiny.cards[0].id === "only-card", "单卡索引的 deck 仍应 7 张且不重复");

    /* 无索引时不许凭空造卡（渲染入口会先加载索引，不会传空 cards） */
    check(KDIY.buildModeCards("deck", null).length === 0, "无索引时不得凭空造卡");

    if (problems.length) {
      console.error("selftest FAIL: " + problems.join("; "));
      if (typeof process !== "undefined" && process.exit) process.exit(1);
      return;
    }
    console.log("selftest OK: single/diy 取索引真实卡，deck 3/2/2 共 7 张，id 均来自 cards-index.json 的 items");
  }

  if (HEADLESS) {
    runSelftest();
    return;
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
