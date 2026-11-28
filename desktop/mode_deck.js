/* 卡组解析面板（框架版）
 *
 * 这一版先把"壳"跑通：
 *   - 中栏：卡组输入（逐行 `Nx 卡名/ID` 的卡表）＋「解析卡组」「载入示例」
 *   - 右栏：解析后走 mode_session 的 7 段模板（当前对象/关键数据/规则与关键词/校验结果/已知缺口/改进建议）
 *   - KARDS `%%` 卡组代码：识别得出来，但解码器还没接；这里明确说"待接入"，不假装解析成功。
 */
(function () {
  "use strict";

  var KDIY = window.KDIY;
  if (!KDIY) return;

  var SAMPLE = "3x 第 101 空降师\n2x 第 101 步兵团\n2x 步兵第 1005 团";
  var SAMPLE_NAME = "示例卡组（7 张）";

  function esc(value) {
    return String(value === null || value === undefined ? "" : value)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;")
      .replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }

  function indexItems() {
    var index = KDIY.getCardsIndex ? KDIY.getCardsIndex() : null;
    return index && Array.isArray(index.items) ? index.items : [];
  }

  function findCard(token) {
    var needle = String(token || "").trim().toLowerCase();
    if (!needle) return null;
    var items = indexItems();
    var i;
    for (i = 0; i < items.length; i++) {
      if (String(items[i].id || "").toLowerCase() === needle) return items[i];
    }
    for (i = 0; i < items.length; i++) {
      if (String(items[i].name || "").toLowerCase() === needle) return items[i];
    }
    for (i = 0; i < items.length; i++) {
      if (String(items[i].name || "").toLowerCase().indexOf(needle) >= 0) return items[i];
    }
    return null;
  }

  function parseList(text) {
    var lines = String(text || "").split(/\r?\n/);
    var cards = [];
    var unknown = [];
    var total = 0;
    for (var i = 0; i < lines.length; i++) {
      var line = lines[i].trim();
      if (!line || line.charAt(0) === "#") continue;
      if (/^%%/.test(line)) return { code: true, raw: line };
      var match = /^(\d+)\s*[xX×]?\s*(.+)$/.exec(line);
      if (!match) { unknown.push(line); continue; }
      var count = parseInt(match[1], 10);
      var token = match[2].trim();
      if (!count || count < 1) { unknown.push(line); continue; }
      var card = findCard(token);
      if (!card) { unknown.push(token); continue; }
      var merged = card;
      if (typeof KDIY.buildModeCards === "function" && KDIY.getCardsIndex) {
        try {
          var full = KDIY.buildModeCards("single", KDIY.getCardsIndex(), card.id);
          if (full && full.length) merged = full[0];
        } catch (e) { /* 详情拿不到就用索引里的字段 */ }
      }
      cards.push({
        id: card.id,
        count: count,
        name: merged.name || card.name,
        cost: merged.cost,
        type: merged.type,
        nation: merged.nation,
        keywords: merged.keywords || [],
        text: merged.text || "",
        card: merged
      });
      total += count;
    }
    return { cards: cards, unknown: unknown, total: total };
  }

  function paintSummary(box, result) {
    if (!box) return;
    if (!result || !result.cards || !result.cards.length) {
      box.innerHTML = "";
      return;
    }
    var kinds = result.cards.length;
    var avg = 0;
    var sum = 0;
    for (var i = 0; i < result.cards.length; i++) {
      var cost = Number(result.cards[i].card && result.cards[i].card.cost);
      if (!isNaN(cost)) { sum += cost * result.cards[i].count; }
    }
    avg = result.total ? (sum / result.total) : 0;
    box.innerHTML = '<span class="deck-chip">张数 <b>' + result.total + "</b></span>"
      + '<span class="deck-chip">卡种 <b>' + kinds + "</b></span>"
      + '<span class="deck-chip">平均费 <b>' + avg.toFixed(2) + "</b></span>"
      + (result.unknown && result.unknown.length
        ? '<span class="deck-chip deck-chip-warn">未识别 <b>' + result.unknown.length + "</b></span>" : "");
  }

  function render(root) {
    var parsed = typeof KDIY.getParsedDeck === "function" ? KDIY.getParsedDeck() : null;
    root.innerHTML =
      '<section id="deck-panel" class="deck-panel">'
      + '<div class="deck-head"><h2>卡组解析</h2>'
      + '<span class="muted">贴 KARDS 卡组代码（<code>%%</code>…）→ 服务端解码 39 张 + 模板/覆盖；也可逐行 <code>3x 卡名/ID</code></span></div>'
      + '<textarea id="deck-input" class="deck-input" spellcheck="false" '
      + 'placeholder="3x 第 101 空降师&#10;2x 第 101 步兵团"></textarea>'
      + '<div class="deck-actions">'
      + '<button type="button" id="deck-parse" class="btn-primary">解析卡组</button>'
      + '<button type="button" id="deck-sample" class="btn-ghost">载入示例</button>'
      + '<span id="deck-status" class="deck-status muted"></span>'
      + '</div>'
      + '<div id="deck-summary" class="deck-summary"></div>'
      + '<div id="deck-gallery" class="deck-gallery"><p class="muted">解析后在这里显示每张卡的卡图。</p></div>'
      + '<p class="deck-note muted">框架版：卡表解析与 7 段分析已通；KARDS <code>%%</code> 卡组代码的解码、按卡组给出改进建议的规则库，是下一步。</p>'
      + "</section>";

    var input = root.querySelector("#deck-input");
    var status = root.querySelector("#deck-status");
    var summary = root.querySelector("#deck-summary");

    function chips(res) {
      var cov = res.coverage || {};
      summary.innerHTML = '<span class="deck-chip">张数 <b>' + res.deck.total + "</b></span>"
        + '<span class="deck-chip">卡种 <b>' + res.deck.distinct + "</b></span>"
        + '<span class="deck-chip">平均费 <b>'
        + (res.curve.mean_cost === null ? "?" : res.curve.mean_cost) + "</b></span>"
        + '<span class="deck-chip">模板未匹配 <b>'
        + ((cov.unmatched || 0) + (cov.missing || 0)) + "</b></span>"
        + '<span class="deck-chip">已实测 <b>' + (cov.probe_ok || 0) + "</b></span>";
    }

    function applyService(res) {
      var cards = (res.cards || []).map(function (card) {
        return { id: card.card_id, count: card.count, name: card.name,
                 cost: card.cost, type: card.type, nation: card.nation,
                 keywords: [], text: "", card: card };
      });
      var payload = {
        deck: { name: "导入卡组", main: res.deck.main, ally: res.deck.ally,
                hq: res.deck.hq, cards: cards },
        totalCards: res.deck.total, source: "card_analysis"
      };
      if (typeof KDIY.showDeck === "function") KDIY.showDeck(payload);
      if (KDIY.Gallery && typeof KDIY.Gallery.renderDeck === "function") {
        KDIY.Gallery.renderDeck(root, cards, { hq: res.deck.hq, main: res.deck.main });
      }
      chips(res);
      status.textContent = "解析完成：" + res.deck.total + " 张 / " + res.deck.distinct
        + " 种；模板完整 " + (res.coverage.complete || 0)
        + "，未匹配 " + ((res.coverage.unmatched || 0) + (res.coverage.missing || 0))
        + "，已实测 " + (res.coverage.probe_ok || 0);
    }

    function analyzeCode(code) {
      status.textContent = "解析中（39 张 + 模板/覆盖）…";
      fetch("/api/deck/analyze", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ code: code, mode: "standard" })
      }).then(function (response) {
        return response.json().then(function (data) { return { ok: response.ok, data: data }; });
      }).then(function (out) {
        if (!out.ok || out.data.status !== "ok") {
          throw new Error(out.data.error || "分析失败");
        }
        applyService(out.data);
      }).catch(function (err) {
        status.textContent = "卡组分析失败：" + (err && err.message ? err.message : err);
      });
    }

    function runParse() {
      var text = input.value;
      if (!text.trim()) {
        status.textContent = "先粘贴卡表，或点「载入示例」。";
        return;
      }
      var result = parseList(text);
      if (result.code) {
        analyzeCode(result.raw);
        return;
      }
      if (!result.cards.length) {
        status.textContent = "没解析出卡：卡名/ID 要能在 cards-index.json 里查到。"
          + (result.unknown.length ? " 未识别：" + result.unknown.slice(0, 3).join("、") : "");
        return;
      }
      var payload = {
        deck: { name: SAMPLE_NAME, cards: result.cards },
        totalCards: result.total,
        source: "卡表粘贴"
      };
      if (typeof KDIY.showDeck === "function") KDIY.showDeck(payload);
      status.textContent = "解析完成：" + result.cards.length + " 种 / " + result.total + " 张";
      if (result.unknown.length) {
        status.textContent += "；未识别 " + result.unknown.length + " 行（" + result.unknown.slice(0, 3).join("、") + "）";
      }
      paintSummary(summary, result);
      if (KDIY.Gallery && typeof KDIY.Gallery.renderDeck === "function") {
        KDIY.Gallery.renderDeck(root, result.cards);
      }
    }

    root.querySelector("#deck-parse").addEventListener("click", runParse);
    root.querySelector("#deck-sample").addEventListener("click", function () {
      input.value = SAMPLE;
      runParse();
    });

    if (parsed && parsed.deck && parsed.deck.cards && parsed.deck.cards.length) {
      input.value = SAMPLE;
      status.textContent = "已解析：" + parsed.deck.cards.length + " 种 / " + (parsed.totalCards || 0) + " 张";
      if (KDIY.Gallery && typeof KDIY.Gallery.renderDeck === "function") {
        KDIY.Gallery.renderDeck(root, parsed.deck.cards);
      }
    }
    return { mounted: true };
  }

  KDIY.ModeDeck = { render: render, parseList: parseList, sample: SAMPLE };
  KDIY.registerMode("deck", { label: "卡组", render: render });
})();
