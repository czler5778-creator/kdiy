/* 单卡占模面板：/api/card/chain 返回这张卡所在研发链，右栏显示系列评价。 */
(function () {
  "use strict";

  var KDIY = window.KDIY;
  if (!KDIY) return;

  function esc(value) {
    return String(value === null || value === undefined ? "" : value)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;")
      .replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }

  function num(value, digits) {
    if (value === null || value === undefined) return "?";
    var number = Number(value);
    return isNaN(number) ? "?" : number.toFixed(digits === undefined ? 1 : digits);
  }

  function remove() {
    var old = document.getElementById("occupancy-section");
    if (old && old.parentNode) old.parentNode.removeChild(old);
  }

  function roleLabel(role) {
    return ({
      research_base: "可独立研发卡",
      research_stage: "阶段卡",
      product: "产物",
      normal: "普通卡",
    })[role] || (role || "普通卡");
  }

  function renderSingle(card) {
    var host = document.getElementById("right-session");
    if (!host) return;
    remove();
    var lines = [
      "身材点：" + num(card.stat_points),
      "关键词点：" + num(card.keyword_points),
      "特效点：" + num(card.effect_points)
        + (card.choice_value ? "（含抉择 " + num(card.choice_value) + "）" : ""),
      "总占模：" + num(card.total_points) + " / 同组预算 " + num(card.budget)
        + " → 残差 " + (card.residual >= 0 ? "+" : "") + num(card.residual),
      "实际费用：" + num(card.effective_cost, 0) + "K"
        + (card.access_tax ? "（额外获取 " + num(card.access_tax, 0) + "K）" : ""),
    ];
    host.insertAdjacentHTML("afterbegin",
      '<section id="occupancy-section" class="review-card" aria-label="占模评析">'
      + '<h2>占模评析 <span class="review-tag">v0 先验</span></h2>'
      + '<div class="review-band">档位：' + esc(card.band || "数据不足") + "</div>"
      + (card.chain_role && card.chain_role !== "normal"
        ? '<p class="review-role">' + esc(roleLabel(card.chain_role)) + "</p>" : "")
      + "<ul>" + lines.map(function (line) { return "<li>" + esc(line) + "</li>"; }).join("")
      + "</ul><p class=\"muted\">置信度 " + esc(card.confidence || "low")
      + "；这是同组效率筛查，不是实战强度结论。</p></section>");
  }

  function renderChain(payload) {
    var cards = payload.cards || [];
    if (!cards.length) { remove(); return; }
    if (cards.length === 1) { renderSingle(cards[0]); return; }
    var host = document.getElementById("right-session");
    if (!host) return;
    remove();
    var root = cards[0];
    var rows = cards.map(function (card) {
      return "<tr>"
        + "<td>" + esc(card.name) + "</td>"
        + "<td>" + esc(roleLabel(card.chain_role)) + "</td>"
        + "<td>" + num(card.effective_cost, 0) + "K</td>"
        + "<td>" + (card.access_tax ? "+" + num(card.access_tax, 0) + "K" : "—") + "</td>"
        + "<td>" + (card.choice_value ? num(card.choice_value) : "—") + "</td>"
        + "<td>" + esc(card.band || "—") + "</td>"
        + "</tr>";
    }).join("");
    host.insertAdjacentHTML("afterbegin",
      '<section id="occupancy-section" class="review-card" aria-label="研发链评析">'
      + '<h2>占模评析 <span class="review-tag">研发链 · v0 先验</span></h2>'
      + '<p class="review-role">根卡：' + esc(root.name) + "；本链 " + cards.length + " 张</p>"
      + '<table class="review-table"><thead><tr><th>卡</th><th>角色</th><th>实际费用</th>'
      + '<th>额外</th><th>抉择</th><th>档位</th></tr></thead><tbody>' + rows + "</tbody></table>"
      + '<p class="muted">阶段卡不做单独档位；产物按累计费用，额外=实际-卡面。'
      + "低置信只用于筛查，不是实战强度结论。</p></section>");
  }

  function show(cardId) {
    if (!cardId) return;
    fetch("/api/card/chain?id=" + encodeURIComponent(cardId), { cache: "no-store" })
      .then(function (res) {
        if (!res.ok) throw new Error("HTTP " + res.status);
        return res.json();
      })
      .then(renderChain)
      .catch(remove);
  }

  KDIY.Occupancy = { show: show, hide: remove };
})();
