/* 卡组两页：评审与优化 / 智能组建。
 * 布局保持不变：左=控制台，中=会话（卡组矩阵是第二 Tab），右=评析/思路。
 */
(function () {
  "use strict";

  var KDIY = window.KDIY;
  if (!KDIY) return;

  var state = {
    review: { code: "", originalCode: "", optimizedCode: "",
              originalPayload: null, payload: null, cards: [], suggestions: [], variants: [],
              ai: null, aiBusy: false, priorQueue: [], aiHistory: [], aiPrevious: null,
              goal: "", style: "balanced", mode: "standard", busy: false },
    build: { payload: null, cards: [], busy: false,
              main: "Germany", ally: "", mode: "standard", style: "balanced",
              goal: "", core: "" }
  };

  function esc(value) {
    return String(value === null || value === undefined ? "" : value)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;")
      .replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }

  function post(url, body) {
    return fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body || {})
    }).then(function (response) {
      return response.json().then(function (data) {
        if (!response.ok || data.status === "error") {
          throw new Error(data.error || data.message || ("HTTP " + response.status));
        }
        return data;
      });
    });
  }

  function postStream(url, body, onEvent) {
    return fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body || {})
    }).then(function (response) {
      if (!response.ok || !response.body) throw new Error("HTTP " + response.status);
      var reader = response.body.getReader();
      var decoder = new TextDecoder();
      var buffer = "";
      function pump() {
        return reader.read().then(function (result) {
          if (result.done) return;
          buffer += decoder.decode(result.value, { stream: true });
          var parts = buffer.split("\n\n");
          buffer = parts.pop();
          parts.forEach(function (part) {
            var line = part.split("\n").find(function (item) { return item.indexOf("data: ") === 0; });
            if (!line) return;
            try { onEvent(JSON.parse(line.slice(6))); } catch (err) { /* ignore malformed event */ }
          });
          return pump();
        });
      }
      return pump();
    });
  }

  var TYPE_LABELS = {
    infantry: "步兵", tank: "坦克", artillery: "炮兵", fighter: "战斗机",
    bomber: "轰炸机", order: "指令", countermeasure: "反制",
  };

  function typeLabel(value) {
    return TYPE_LABELS[value] || label("types", value);
  }

  function label(group, value) {
    var i18n = typeof KDIY.getI18n === "function" ? KDIY.getI18n() : null;
    if (i18n && i18n[group] && i18n[group][value]) return i18n[group][value];
    return value || "未知";
  }

  function toGalleryCards(cards) {
    return (cards || []).map(function (card) {
      return {
        id: card.card_id || card.id,
        count: card.count || 1,
        name: card.name,
        card: card
      };
    });
  }

  function cardName(card) {
    return card && (card.name || card.card_id || card.id) || "未知";
  }

  function deckStats(payload) {
    var cards = payload.cards || [];
    var total = 0;
    var sum = 0;
    var known = 0;
    cards.forEach(function (card) {
      total += card.count || 0;
      if (typeof card.cost === "number") {
        sum += card.cost * (card.count || 0);
        known += card.count || 0;
      }
    });
    return {
      total: payload.deck && payload.deck.total || total,
      distinct: payload.deck && payload.deck.distinct || cards.length,
      avg: known ? Math.round((sum / known) * 100) / 100 : null,
      validation: payload.validation || {}
    };
  }

  function renderDeckPreview(container, cards, galleryId, options) {
    if (!container) return;
    if (!cards || !cards.length) {
      container.innerHTML = '<div class="deck-preview-head">卡组预览</div>'
        + '<p class="muted">解析/生成后显示。</p>';
      return;
    }
    var total = cards.reduce(function (sum, card) { return sum + (card.count || 0); }, 0);
    var title = (options && options.title) || "卡组预览";
    container.innerHTML = '<div class="deck-preview-head">' + esc(title) + ' <b>' + total + "/39</b></div>"
      + '<div id="' + esc(galleryId) + '"></div>';
    if (KDIY.Gallery && typeof KDIY.Gallery.renderDeck === "function") {
      var opts = { galleryId: galleryId, selectable: false, silent: true };
      if (options) {
        if (options.hq) opts.hq = options.hq;
        if (options.main) opts.main = options.main;
      }
      KDIY.Gallery.renderDeck(container, toGalleryCards(cards), opts);
    }
  }

  function renderDeckCompare(root) {
    var st = state.review;
    var box = root.querySelector("#review-compare");
    if (!box) return;
    if (!st.originalPayload) {
      box.innerHTML = '<p class="muted">解析后显示原卡组 / 优化后对照。</p>';
      return;
    }
    box.innerHTML = '<div id="compare-original"></div><div id="compare-optimized"></div>';
    renderDeckPreview(box.querySelector("#compare-original"),
      st.originalPayload.cards, "compare-original-gallery",
      {hq: st.originalPayload.deck.hq, main: st.originalPayload.deck.main, title: "原卡组"});
    renderDeckPreview(box.querySelector("#compare-optimized"),
      (st.payload || st.originalPayload).cards, "compare-optimized-gallery",
      {hq: (st.payload || st.originalPayload).deck.hq,
       main: (st.payload || st.originalPayload).deck.main, title: "优化后"});
  }

  function copyCode(text) {
    if (!text) return;
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(function () {
        setStatus("卡组代码已复制");
      }, function () { setStatus("复制失败，请手动选择"); });
    } else {
      setStatus("当前浏览器不支持剪贴板，请手动选择");
    }
  }

  function renderReviewLeft(root) {
    var st = state.review;
    var modeStandard = st.mode === "standard" ? " selected" : "";
    var modeClassic = st.mode === "classic" ? " selected" : "";
    var styleBalanced = st.style === "balanced" ? " selected" : "";
    var styleAggro = st.style === "aggro" ? " selected" : "";
    var styleControl = st.style === "control" ? " selected" : "";
    root.innerHTML = '<section class="deck-page-left">'
      + '<div class="deck-page-title">卡组评审与优化</div>'
      + '<p class="muted">先导入卡组，再优化；原卡组与优化后分开显示，所有建议先预览。</p>'
      + '<label class="deck-field"><span>原卡组代码</span>'
      + '<div class="deck-code-row"><textarea id="review-code" class="deck-input" spellcheck="false" placeholder="导入 %% 卡组代码">'
      + esc(st.originalCode || st.code) + '</textarea>'
      + '<button type="button" id="review-copy-original" class="btn-ghost deck-copy">复制</button></div></label>'
      + '<label class="deck-field"><span>优化后代码</span>'
      + '<div class="deck-code-row"><textarea id="review-code-optimized" class="deck-input" spellcheck="false" readonly placeholder="优化/应用建议后生成">'
      + esc(st.optimizedCode || st.code) + '</textarea>'
      + '<button type="button" id="review-copy-optimized" class="btn-ghost deck-copy">复制</button></div></label>'
      + '<div id="review-compare" class="deck-compare"></div>'
      + '<div class="deck-row">'
      + '<label class="deck-field"><span>模式</span><select id="review-mode"><option value="standard"' + modeStandard + '>standard</option><option value="classic"' + modeClassic + '>classic</option></select></label>'
      + '<label class="deck-field"><span>风格</span><select id="review-style"><option value="balanced"' + styleBalanced + '>中速</option><option value="aggro"' + styleAggro + '>快攻</option><option value="control"' + styleControl + '>控制</option></select></label>'
      + '</div>'
      + '<label class="deck-field"><span>目标（可选）</span><input id="review-goal" class="deck-input" value="' + esc(st.goal) + '" placeholder="例如：中速老兵 / 补解场"></label>'
      + '<label class="deck-field"><span>最多换几张</span><select id="review-max"><option value="1">1</option><option value="2" selected>2</option><option value="3">3</option></select></label>'
      + '<div class="deck-actions">'
      + '<button type="button" id="review-parse" class="btn-primary">解析</button>'
      + '<button type="button" id="review-optimize" class="btn-ghost">优化</button>'
      + '<button type="button" id="review-ai" class="btn-ghost"' + (st.aiBusy ? ' disabled' : '') + '>'
      + (st.aiBusy ? 'AI 评审中…' : 'AI 深评') + '</button>'
      + '</div>'
      + '<div id="review-status" class="deck-status muted">' + (st.originalPayload ? "已解析" : "未解析") + "</div>"
      + '<div id="review-suggestions" class="deck-suggestions"></div>'
      + "</section>";
    renderDeckCompare(root);
    if (st.originalPayload) renderSuggestions(root);
    root.querySelector("#review-parse").addEventListener("click", parseReview);
    root.querySelector("#review-optimize").addEventListener("click", optimizeReview);
    root.querySelector("#review-ai").addEventListener("click", runAIReview);
    root.querySelector("#review-copy-original").addEventListener("click", function () {
      copyCode(st.originalCode || st.code);
    });
    root.querySelector("#review-copy-optimized").addEventListener("click", function () {
      copyCode(st.optimizedCode || st.code);
    });
  }

  function rebuildPayload(axis) {
    return {
      code: state.review.code,
      mode: state.review.mode,
      goal: state.review.goal,
      style: state.review.style,
      max_changes: Number(document.getElementById("review-max").value || 3),
      constraints: {}
    };
  }

  function suggestAxes() {
    var st = state.review;
    if (!st.code) {
      setStatus("先解析卡组");
      if (KDIY.Chat && KDIY.Chat.pushBot) KDIY.Chat.pushBot("先解析卡组，再推荐轴。");
      return;
    }
    setStatus("根据目标评估可选轴…");
    post("/api/deck/rebuild", rebuildPayload()).then(function (payload) {
      var choices = (payload.recommendation && payload.recommendation.axis_choices) || [];
      setStatus(choices.length ? "已推荐 " + choices.length + " 个轴，请在会话中选择" : "没有找到可行的轴方案");
      if (KDIY.Chat && KDIY.Chat.pushAxisChoices) {
        KDIY.Chat.pushAxisChoices(
          (payload.recommendation && payload.recommendation.text) || "可选轴如下：",
          choices
        );
      }
    }).catch(function (err) { setStatus("轴推荐失败：" + err.message); });
  }

  function rebuildAxis(axis) {
    var st = state.review;
    if (!st.code) return;
    setStatus("计算「" + axis + "」轴重构…");
    var body = rebuildPayload(axis);
    body.target_axis = axis;
    post("/api/deck/rebuild", body).then(function (payload) {
      var variant = (payload.variants || [])[0];
      if (!variant) {
        setStatus("没有找到该轴的可行方案");
        if (KDIY.Chat && KDIY.Chat.pushBot) KDIY.Chat.pushBot("没有找到该轴的可行方案。");
        return;
      }
      st.rebuildVariant = variant;
      setStatus("已生成「" + (variant.axis_label || axis) + "」方案，可在会话中应用");
      if (KDIY.Chat && KDIY.Chat.pushAxisResult) {
        KDIY.Chat.pushAxisResult(
          (variant.operation || "修改") + "「" + (variant.axis_label || axis) + "」"
          + variant.before_axis + "→" + variant.after_axis + "，Δ" + variant.delta,
          function () { applyRebuild(); },
          "应用这个轴方案"
        );
      }
    }).catch(function (err) { setStatus("轴重构失败：" + err.message); });
  }

  function applyRebuild() {
    var item = state.review.rebuildVariant;
    if (!item || !item.after_code) return;
    post("/api/deck/review", { code: item.after_code, mode: state.review.mode })
      .then(function (payload) {
        state.review.code = item.after_code;
        state.review.optimizedCode = item.after_code;
        state.review.payload = payload;
        state.review.cards = payload.cards || [];
        state.review.rebuildVariant = null;
        renderReviewCenter();
        renderReviewRight();
        renderReviewLeft(document.getElementById("deck-left"));
        setStatus("已应用轴重构：" + (item.axis_label || item.target_axis));
      })
      .catch(function (err) { setStatus("应用失败：" + err.message); });
  }

  function renderSuggestions(root) {
    var box = root.querySelector("#review-suggestions");
    if (box) box.innerHTML = "";
  }

  function renderBuildLeft(root) {
    var st = state.build;
    function sel(value) { return st.main === value ? " selected" : ""; }
    function asel(value) { return st.ally === value ? " selected" : ""; }
    function msel(value) { return st.mode === value ? " selected" : ""; }
    function ssel(value) { return st.style === value ? " selected" : ""; }
    root.innerHTML = '<section class="deck-page-left">'
      + '<div class="deck-page-title">智能组建卡组</div>'
      + '<p class="muted">生成合法种子，再在会话里微调；不会自动覆盖当前卡组。</p>'
      + '<div class="deck-row">'
      + '<label class="deck-field"><span>主国</span><select id="build-main">'
      + ["Germany", "Soviet", "USA", "Britain", "Japan", "France", "Italy", "Finland", "Poland", "Anzac"]
        .map(function (n) { return '<option value="' + n + '"' + sel(n) + ">" + n + "</option>"; }).join("")
      + '</select></label>'
      + '<label class="deck-field"><span>盟国</span><select id="build-ally">'
      + '<option value=""' + asel("") + ">无</option>"
      + ["Soviet", "Germany", "USA", "Britain", "Japan", "Italy", "Finland"]
        .map(function (n) { return '<option value="' + n + '"' + asel(n) + ">" + n + "</option>"; }).join("")
      + '</select></label>'
      + '</div>'
      + '<div class="deck-row">'
      + '<label class="deck-field"><span>模式</span><select id="build-mode">'
      + '<option value="standard"' + msel("standard") + '>standard</option>'
      + '<option value="classic"' + msel("classic") + '>classic</option></select></label>'
      + '<label class="deck-field"><span>风格</span><select id="build-style">'
      + '<option value="balanced"' + ssel("balanced") + '>中速</option>'
      + '<option value="aggro"' + ssel("aggro") + '>快攻</option>'
      + '<option value="control"' + ssel("control") + '>控制</option></select></label>'
      + '</div>'
      + '<label class="deck-field"><span>目标</span><input id="build-goal" class="deck-input" value="' + esc(st.goal) + '" placeholder="例如：德苏老兵 / 中速"></label>'
      + '<label class="deck-field"><span>核心卡（可选，Nx 卡名/ID）</span><textarea id="build-core" class="deck-input" spellcheck="false" placeholder="2x 102_grenadier">' + esc(st.core) + '</textarea></label>'
      + '<div class="deck-actions"><button type="button" id="build-run" class="btn-primary">生成种子</button></div>'
      + '<div id="build-status" class="deck-status muted">' + (st.payload ? "已生成" : "未生成") + "</div>"
      + '<div id="build-deck-preview" class="deck-left-preview"></div>'
      + "</section>";
    renderDeckPreview(root.querySelector("#build-deck-preview"),
      state.build.payload && state.build.payload.cards, "build-gallery-slot",
      state.build.payload ? {hq: state.build.payload.deck.hq, main: state.build.payload.main} : null);
    root.querySelector("#build-run").addEventListener("click", runBuild);
  }

  function renderCenter(name, root) {
    if (!root) return;
    root.innerHTML = '<div id="deck-page-center" class="deck-page-center"></div>';
  }

  function renderReviewCenter() {
    var root = document.getElementById("center-workspace");
    if (!root) return;
    var payload = state.review.payload;
    if (!payload) {
      root.innerHTML = '<p class="muted">解析卡组后，这里显示卡组矩阵；会话仍在上方。</p>';
      return;
    }
    var stats = deckStats(payload);
    root.innerHTML = '<div class="deck-page-summary">'
      + '<b>' + stats.total + "/39</b> · " + esc(label("nations", payload.deck.main))
      + (payload.deck.ally ? " + " + esc(label("nations", payload.deck.ally)) : "")
      + " · 平均费 " + (stats.avg === null ? "?" : stats.avg)
      + " · " + (stats.validation.valid ? "校验✓" : "校验✗")
      + "</div><div id=\"deck-gallery\" class=\"deck-gallery\"></div>";
    if (KDIY.Gallery && typeof KDIY.Gallery.renderDeck === "function") {
      KDIY.Gallery.renderDeck(root, toGalleryCards(payload.cards), {
        hq: payload.deck.hq, main: payload.deck.main
      });
    }
  }

  function renderBuildCenter() {
    var root = document.getElementById("center-workspace");
    if (!root) return;
    var payload = state.build.payload;
    if (!payload || !payload.cards) {
      root.innerHTML = '<p class="muted">生成种子后，这里显示草案矩阵；会话仍在上方。</p>';
      return;
    }
    var stats = deckStats(payload);
    root.innerHTML = '<div class="deck-page-summary">'
      + '<b>' + stats.total + "/39</b> · " + esc(label("nations", payload.main))
      + (payload.ally ? " + " + esc(label("nations", payload.ally)) : "")
      + " · 平均费 " + (stats.avg === null ? "?" : stats.avg)
      + " · " + (payload.validation.valid ? "校验✓" : "校验✗")
      + "</div><div id=\"deck-gallery\" class=\"deck-gallery\"></div>";
    if (KDIY.Gallery && typeof KDIY.Gallery.renderDeck === "function") {
      KDIY.Gallery.renderDeck(root, toGalleryCards(payload.cards), {
        hq: payload.deck.hq, main: payload.deck.main
      });
    }
  }

  function aiReviewHtml(result) {
    if (!result) return '<p class="muted">点击左侧“AI 深评”生成；不影响程序筛查。</p>';
    if (result.status === "error") {
      return '<p class="rv-warn">AI 不可用：' + esc((result.error && result.error.code) || "ERROR")
        + " · " + esc((result.error && result.error.message) || "未知错误") + "</p>";
    }
    var review = result.review || {};
    var evidence = review.evidence || [];
    var changes = review.proposed_changes || [];
    var alternatives = review.alternatives || [];
    var audits = review.prior_audit || [];
    var disagreements = review.disagreements || [];
    return '<p class="rv-text"><b>' + esc(review.verdict || "") + "</b></p>"
      + '<p class="muted">置信 ' + esc(review.confidence || "low") + " · "
      + esc((review.unverified || []).length) + " 个未验证项</p>"
      + '<p>' + esc(review.summary || "") + "</p>"
      + (evidence.length ? '<p class="muted">证据：' + evidence.slice(0, 6).map(function (item) {
        return esc(item.card_id || item.tool || item.kind) + (item.field ? "·" + esc(item.field) : "");
      }).join("、") + "</p>" : "")
      + (disagreements.length ? '<p class="rv-warn">与程序分歧：' + disagreements.map(function (item) {
        return esc((item.with || "?") + " " + (item.program || "?") + "→" + (item.ai || "?"));
      }).join("；") + "</p>" : "")
      + (state.review.aiPrevious && state.review.aiPrevious.review
        ? '<div class="ai-compare"><p class="muted">复评对比</p><p>上次：'
          + esc((state.review.aiPrevious.review.verdict || "").slice(0, 90)) + "（"
          + esc(state.review.aiPrevious.review.confidence || "?") + "）</p><p>本次："
          + esc((review.verdict || "").slice(0, 90)) + "（"
          + esc(review.confidence || "?") + "）</p></div>" : "")
      + (changes.length ? '<p>建议：' + changes.map(function (item) {
        return esc(item.remove || "?") + "→" + esc(item.add || "?");
      }).join("；") + (review.after_code ? "</p>"
        + '<button type="button" id="ai-apply-code" class="btn-primary">应用为优化后代码</button>'
        + '<button type="button" id="ai-apply-rereview" class="btn-ghost">应用并复评</button>'
        + '<span class="muted">仅卡组合法，效果适用性未校验</span>' : "</p>") : "")
      + (alternatives.length ? '<details class="ai-alternatives"><summary>备选方案（'
        + alternatives.length + "）</summary><ul>"
        + alternatives.map(function (item) {
          return "<li><b>" + esc(item.remove || "?") + "→" + esc(item.add || "?") + "</b>"
            + " · 优点：" + esc(item.pros || "") + " · 缺点：" + esc(item.cons || "")
            + " · 适用：" + esc(item.when || "") + " · 保留：" + esc(item.keep_when || "")
            + (item.validated ? " · 构筑合法" : "") + "</li>";
        }).join("") + "</ul></details>" : "")
      + (audits.length ? '<p class="muted">先验审计：' + audits.slice(0, 6).map(function (item) {
        return esc(item.card_id || "?") + "=" + esc(item.status || "?");
      }).join("、") + "（未写回）</p>" : "")
      + (state.review.priorQueue && state.review.priorQueue.length
        ? '<div class="ai-prior-queue"><p class="muted">待审先验提案：</p>'
          + state.review.priorQueue.slice(0, 3).map(function (item) {
            return '<div class="ai-prior-item"><span>' + esc(item.card_id || "?")
              + " · " + esc(item.status || "?") + "</span>"
              + '<button type="button" class="ai-prior-btn" data-prior-id="' + esc(item.dedupe)
              + '" data-decision="accepted">接受</button>'
              + '<button type="button" class="ai-prior-btn" data-prior-id="' + esc(item.dedupe)
              + '" data-decision="rejected">拒绝</button>'
              + (item.decision === "accepted"
                ? '<button type="button" class="ai-prior-btn" data-apply-id="' + esc(item.dedupe)
                  + '">应用</button>' : "")
              + "</div>";
          }).join("") + "</div>" : "")
      + (result.status === "ok" ? '<div class="ai-followup">'
        + '<div id="ai-followup-history"></div>'
        + '<div class="ai-followup-row"><input id="ai-followup-q" type="text" '
        + 'placeholder="追问：例如哪张最该换？"><button type="button" id="ai-followup-run">追问</button></div>'
        + "</div>" : "");
  }

  function renderReviewRight() {
    var host = document.querySelector("#right-session");
    if (!host) return;
    var st = state.review;
    var payload = st.payload;
    if (!payload) {
      host.innerHTML = '<p class="muted">导入卡组后显示卡组评审与结构。</p>'
        + '<section class="rv-block"><h3>AI 深评</h3>' + aiReviewHtml(st.ai) + "</section>";
      return;
    }
    var stats = deckStats(payload);
    var summary = payload.summary || {};
    var findings = payload.findings || [];
    var packages = payload.packages || [];
    var strengths = payload.strengths || [];
    var weaknesses = payload.weaknesses || [];
    var cards = payload.cards || [];
    var opening = payload.opening || [];
    var keyCards = payload.key_cards || [];
    var types = payload.type_counts || {};
    var curve = (payload.curve && payload.curve.hist) || {};
    var grade = payload.grade || {};
    var gradeDims = grade.dimensions || {};
    var confidence = payload.confidence || {};
    var unknown = payload.unknown_cards || [];
    var topChanges = payload.top_changes || [];
    var openingProb = payload.opening_probability || {};
    var archetype = payload.archetype || {};
    var packageGraph = payload.package_graph || [];
    var threatCoverage = payload.threat_coverage || {};
    var dimLabels = {
      legality: "合法性", structure: "结构", synergy: "协同",
      consistency: "一致性", direction: "方向"
    };
    function dimsHtml() {
      return Object.keys(dimLabels).map(function (key) {
        var item = gradeDims[key];
        if (!item) return "";
        return '<div class="rv-dim"><span>' + esc(dimLabels[key]) + "</span>"
          + '<b>' + esc(item.letter) + "</b>"
          + '<div class="rv-dim-bar"><i style="width:' + Math.max(2, Number(item.score) || 0) + '%"></i></div></div>';
      }).join("");
    }
    host.innerHTML = '<section class="review-panel">'
      + '<div class="rv-head"><div class="rv-title">卡组评审</div>'
      + '<div class="rv-grade-line">'
      + (grade.letter ? '<b class="rv-grade-letter">' + esc(grade.letter) + "</b>" : "")
      + '<span>结构评级</span>'
      + '<span>置信' + esc(confidence.label || "?") + "</span>"
      + (confidence.evidence_coverage !== undefined
        ? '<span>证据覆盖 ' + Math.round((Number(confidence.evidence_coverage) || 0) * 100) + "%</span>" : "")
      + (grade.stability ? '<span>稳定性 ' + esc(grade.stability) + "</span>" : "")
      + "</div>"
      + '<div class="rv-meta">' + stats.total + " 张 · " + esc(label("nations", payload.deck.main))
      + (payload.deck.ally ? " + " + esc(label("nations", payload.deck.ally)) : "")
      + " · " + (stats.validation.valid ? "校验通过" : "校验失败") + "</div></div>"
      + '<section class="rv-block"><h3>卡组解析</h3>'
      + '<div class="rv-grid"><div>平均费 <b>' + (stats.avg === null ? "?" : stats.avg) + "</b></div>"
      + '<div>卡种 <b>' + stats.distinct + "</b></div>"
      + '<div>低置信 <b>' + (summary.low_confidence || 0) + "</b></div>"
      + '<div>部分估值 <b>' + (summary.partial_theory || 0) + "</b></div>"
      + '<div>平均卡组值 <b>' + (summary.avg_deck_value === null ? "?" : summary.avg_deck_value) + "</b></div>"
      + '<div>平均稳定性 <b>' + (summary.avg_consistency === null ? "?" : summary.avg_consistency) + "</b></div>"
      + '<div>卡位压缩 <b>' + (summary.slot_total || 0) + "</b></div></div>"
      + '<p>类型：' + (Object.keys(types).length
        ? Object.keys(types).map(function (key) {
          return '<span class="rv-chip">' + esc(typeLabel(key)) + " " + types[key] + "</span>";
        }).join("") : "未知") + "</p>"
      + '<p>曲线：' + (Object.keys(curve).length
        ? Object.keys(curve).map(function (key) {
          return '<span class="rv-chip">' + key + "费 " + curve[key] + "</span>";
        }).join("") : "未知") + "</p>"
      + (unknown.length ? '<p class="rv-warn">未收录：' + unknown.slice(0, 5).map(function (card) {
        return esc(card.name) + "×" + card.count;
      }).join("、") + (unknown.length > 5 ? " 等" : "") + "</p>" : "")
      + "</section>"
      + (openingProb.by_turn ? '<section class="rv-block"><h3>起手概率</h3>'
        + '<div class="rv-grid"><div>无≤2费起手 <b>' + esc(openingProb.p_no_early) + "%</b></div>"
        + '<div>≥3张6费+ <b>' + esc(openingProb.p_high_clump) + "%</b></div>"
        + '<div>手牌假设 <b>' + esc((openingProb.assumptions && openingProb.assumptions.hand) || 4) + " 张</b></div></div>"
        + '<p>' + openingProb.by_turn.map(function (turn) {
          return "T" + turn.turn + " " + turn.p_playable + "%";
        }).join(" · ") + "</p>"
        + '<p class="muted">无放回静态概率；未计换牌/对手互动，不是胜率。</p></section>' : "")
      + (archetype.checks ? '<section class="rv-block"><h3>原型 / 目标区间</h3>'
        + '<p><b>' + esc(archetype.label || archetype.key || "未知") + "</b> · "
        + esc(archetype.source || "") + " · 前期 " + esc(archetype.early) + " 张（目标 ≥"
        + esc(archetype.early_min) + "，" + esc(archetype.early_status) + "）</p>"
        + '<table class="review-table"><thead><tr><th>轴</th><th>当前</th><th>目标</th><th>状态</th></tr></thead><tbody>'
        + archetype.checks.map(function (item) {
          return "<tr><td>" + esc(item.label) + "</td><td>" + esc(item.count) + "</td><td>"
            + esc(item.target[0] + "–" + item.target[1]) + "</td><td>" + esc(item.status) + "</td></tr>";
        }).join("") + "</tbody></table>"
        + '<p class="muted">' + esc(archetype.note || "启发式目标区间，不是胜率。") + "</p></section>" : "")
      + (grade.letter ? '<section class="rv-block"><h3>结构评级</h3>'
        + '<div class="rv-dims">' + dimsHtml() + "</div>"
        + '<p class="muted">五维结构评级，不是胜率；低置信/未收录会降低结论置信。</p></section>' : "")
      + '<section class="rv-block"><h3>结构判断</h3>'
      + '<p class="rv-text">' + esc(payload.verdict || "暂无判断") + "</p></section>"
      + '<section class="rv-block"><h3>优势</h3>'
      + (strengths.length ? "<ul>" + strengths.map(function (item) { return "<li>" + esc(item) + "</li>"; }).join("") + "</ul>"
        : '<p class="muted">未识别明确优势。</p>') + "</section>"
      + '<section class="rv-block"><h3>短板</h3>'
      + (weaknesses.length ? "<ul>" + weaknesses.map(function (item) { return "<li>" + esc(item) + "</li>"; }).join("") + "</ul>"
        : '<p class="muted">未识别明显结构短板。</p>') + "</section>"
      + '<section class="rv-block"><h3>优先修改</h3>'
      + (topChanges.length ? '<ol class="rv-changes">' + topChanges.map(function (item) {
        return "<li><b>" + esc(item.action) + "</b><span>" + esc(item.reason) + "</span></li>";
      }).join("") + "</ol>" : '<p class="muted">暂无建议。</p>') + "</section>"
      + '<section class="rv-block"><h3>轴 / 包</h3><table class="review-table"><thead><tr>'
      + "<th>轴</th><th>主角色</th><th>唯一</th><th>状态</th></tr></thead><tbody>"
      + packages.map(function (item) {
        return "<tr><td>" + esc(item.label) + "</td><td>" + esc(item.count)
          + (item.raw_count !== undefined ? ' <span class="muted">/ ' + esc(item.raw_count) + " 全角色</span>" : "")
          + "</td><td>" + esc(item.unique === undefined ? "-" : item.unique) + "</td><td>"
          + esc(item.status) + "</td></tr>";
      }).join("") + "</tbody></table></section>"
      + (packageGraph.length ? '<section class="rv-block"><h3>包协同</h3>'
        + '<table class="review-table"><thead><tr><th>包</th><th>状态</th><th>开牌 → 收益</th></tr></thead><tbody>'
        + packageGraph.map(function (item) {
          var enablers = (item.enablers || []).slice(0, 3).map(function (card) {
            return esc(card.name) + "×" + card.count;
          }).join("、") || "—";
          var payoffs = (item.payoffs || []).slice(0, 3).map(function (card) {
            return esc(card.name) + "×" + card.count;
          }).join("、") || "—";
          return "<tr><td>" + esc(item.label) + "</td><td>" + esc(item.status) + "</td><td>"
            + enablers + " → " + payoffs + "</td></tr>";
        }).join("") + "</tbody></table>"
        + '<p class="muted">包协同是启发式：开牌/收益都要有，才叫完整；不是胜率。</p></section>' : "")
      + (threatCoverage.matrix ? '<section class="rv-block"><h3>威胁覆盖</h3>'
        + '<table class="review-table"><thead><tr><th>威胁</th><th>状态</th><th>候选答案</th></tr></thead><tbody>'
        + threatCoverage.matrix.map(function (item) {
          var names = (item.answers || []).slice(0, 3).map(function (card) {
            return esc(card.name) + "×" + card.count;
          }).join("、") || "—";
          return "<tr><td>" + esc(item.label) + "</td><td>" + esc(item.status) + "</td><td>"
            + names + "</td></tr>";
        }).join("") + "</tbody></table>"
        + '<p class="muted">' + esc(threatCoverage.note || "启发式，不是规则保证。") + "</p></section>" : "")
      + '<section class="rv-block"><h3>使用方向</h3>'
      + '<p><b>' + esc((payload.direction && payload.direction.pace) || "未知") + "</b></p>"
      + '<p>' + esc((payload.direction && payload.direction.plan) || "") + "</p></section>"
      + '<section class="rv-block"><h3>起手候选</h3>'
      + (opening.length ? '<div class="rv-chips">' + opening.map(function (card) {
        return '<span class="rv-chip">' + card.count + "× " + esc(card.name) + " " + card.cost + "K</span>";
      }).join("") + "</div>" : '<p class="muted">没有≤2费卡。</p>') + "</section>"
      + '<section class="rv-block"><h3>关键卡</h3>'
      + (keyCards.length ? '<div class="rv-chips">' + keyCards.map(function (card) {
        return '<span class="rv-chip">' + esc(card.name) + " · " + esc(card.band || "数据不足") + "</span>";
      }).join("") + "</div>" : '<p class="muted">暂无。</p>') + "</section>"
      + '<section class="rv-block"><h3>问题</h3>'
      + (findings.length ? "<ul>" + findings.map(function (finding) {
        return "<li>" + esc(finding.message || finding.code) + "</li>";
      }).join("") + "</ul>" : '<p class="muted">没有触发预设问题；不代表策略已通过。</p>')
      + "</section>"
      + '<section class="rv-block"><h3>卡牌评审摘要</h3><ul>'
      + cards.slice(0, 8).map(function (card) {
        return "<li>" + card.count + "× " + esc(card.name) + " · " + esc(card.band || "数据不足")
          + " · " + esc(card.confidence || "low") + "</li>";
      }).join("") + "</ul>"
      + (cards.length > 8 ? '<p class="muted">另有 ' + (cards.length - 8) + " 张，点击中栏卡图查看完整评析。</p>" : "")
      + "</section>"
      + '<section class="rv-block"><h3>AI 深评</h3>' + aiReviewHtml(st.ai) + "</section>"
      + '<p class="muted">卡组评审是结构/合规筛查，包含卡牌摘要；完整 CardReview 点击单卡查看。不是胜率。</p></section>';
    var aiApply = host.querySelector("#ai-apply-code");
    if (aiApply) {
      aiApply.addEventListener("click", function () {
        if (!st.ai || !st.ai.review || !st.ai.review.after_code) return;
        st.optimizedCode = st.ai.review.after_code;
        var ta = document.getElementById("review-code-optimized");
        if (ta) ta.value = st.optimizedCode;
        renderDeckCompare(document.getElementById("deck-left"));
        renderReviewCenter();
        setStatus("已把 AI 建议写入“优化后代码”，原卡组未改");
      });
    }
    var aiRe = host.querySelector("#ai-apply-rereview");
    if (aiRe) {
      aiRe.addEventListener("click", function () {
        if (!st.ai || !st.ai.review || !st.ai.review.after_code) return;
        st.optimizedCode = st.ai.review.after_code;
        var ta = document.getElementById("review-code-optimized");
        if (ta) ta.value = st.optimizedCode;
        renderDeckCompare(document.getElementById("deck-left"));
        renderReviewCenter();
        runAIReview(st.ai.review.after_code);
      });
    }
    Array.prototype.forEach.call(host.querySelectorAll(".ai-prior-btn"), function (button) {
      button.addEventListener("click", function () {
        var id = button.getAttribute("data-prior-id");
        var decision = button.getAttribute("data-decision");
        post("/api/ai/prior-decision", { id: id, decision: decision, reason: "UI review" })
          .then(function () { return loadPriorQueue(); })
          .then(function () { renderReviewRight(); })
          .catch(function (err) { setStatus("先验提案操作失败：" + err.message); });
      });
    });
    Array.prototype.forEach.call(host.querySelectorAll("[data-apply-id]"), function (button) {
      button.addEventListener("click", function () {
        var id = button.getAttribute("data-apply-id");
        post("/api/ai/prior-apply", { id: id })
          .then(function () { return loadPriorQueue(); })
          .then(function () { renderReviewRight(); setStatus("先验已写入 overlay（未改占用数据）"); })
          .catch(function (err) { setStatus("先验应用失败：" + err.message); });
      });
    });
    var followBtn = host.querySelector("#ai-followup-run");
    var followInput = host.querySelector("#ai-followup-q");
    if (followBtn && followInput) {
      followBtn.addEventListener("click", function () { runFollowup(followInput.value); });
      followInput.addEventListener("keydown", function (event) {
        if (event.key === "Enter") runFollowup(followInput.value);
      });
      renderFollowupHistory();
    }
  }

  function runFollowup(question) {
    var st = state.review;
    question = String(question || "").trim();
    if (!question || !st.ai || !st.ai.review) return;
    st.aiHistory.push({ role: "user", text: question });
    renderFollowupHistory();
    var input = document.getElementById("ai-followup-q");
    if (input) input.value = "";
    post("/api/ai/review/followup", {
      code: st.code, mode: st.mode, goal: st.goal,
      review: st.ai.review, question: question, history: st.aiHistory
    }).then(function (payload) {
      var text = payload.status === "ok" && payload.followup
        ? payload.followup.answer
        : "AI 追问失败：" + ((payload.error && payload.error.code) || "ERROR");
      st.aiHistory.push({ role: "assistant", text: text });
      saveAISession();
      renderFollowupHistory();
    }).catch(function (err) {
      st.aiHistory.push({ role: "assistant", text: "AI 追问失败：" + err.message });
      saveAISession();
      renderFollowupHistory();
    });
  }

  function renderFollowupHistory() {
    var host = document.getElementById("ai-followup-history");
    if (!host) return;
    host.innerHTML = (state.review.aiHistory || []).map(function (item) {
      return '<p class="ai-followup-' + esc(item.role) + '">'
        + esc(item.role === "user" ? "你：" : "AI：") + esc(item.text) + "</p>";
    }).join("");
  }

  function renderBuildRight() {
    var host = document.querySelector("#right-session");
    if (!host) return;
    var payload = state.build.payload;
    if (!payload || !payload.cards) {
      host.innerHTML = '<p class="muted">生成种子后显示构建说明。</p>';
      return;
    }
    var stats = deckStats(payload);
    host.innerHTML = '<section class="review-panel">'
      + '<div class="rv-head"><div class="rv-title">组建说明</div>'
      + '<div class="rv-meta">' + stats.total + " 张 · " + esc(label("nations", payload.main))
      + (payload.ally ? " + " + esc(label("nations", payload.ally)) : "")
      + " · " + (payload.validation.valid ? "合法" : "不合法") + "</div></div>"
      + '<section class="rv-block"><h3>种子</h3>'
      + '<p class="rv-text">' + esc(payload.goal || "未填写目标") + "</p>"
      + '<p class="muted">' + esc(payload.scope || "") + "</p>"
      + '<p class="muted">分析：新单卡体系（占模/档位/置信度/卡组值 + 元效果角色）；旧层只做候选池与合法性。</p>' 
      + '<p>平均费 ' + (stats.avg === null ? "?" : stats.avg) + " · 低置信 "
      + (payload.stats && payload.stats.low_confidence || 0) + "</p></section>"
      + '<section class="rv-block"><h3>卡表</h3><ul>'
      + (payload.cards || []).map(function (card) {
        return "<li>" + (card.count || 1) + "× " + esc(card.name)
          + " · " + esc(label("types", card.type)) + " · " + (card.band || "数据不足") + "</li>";
      }).join("") + "</ul></section>"
      + '<p class="muted">确定性种子，不是胜率最优；采用前请人工确认。</p>'
      + '<button type="button" id="build-open-review" class="btn-primary">采用并评审</button></section>';
    var open = host.querySelector("#build-open-review");
    if (open) open.addEventListener("click", openBuildInReview);
  }

  function openBuildInReview() {
    var payload = state.build.payload;
    if (!payload || !payload.code) { setStatus("先生成种子"); return; }
    state.review.code = payload.code;
    if (KDIY.switchMode) KDIY.switchMode("deck_review");
    setTimeout(parseReview, 80);
  }

  function render(name) {
    var left = document.getElementById("deck-left");
    if (left) {
      left.hidden = false;
      if (name === "deck_review") renderReviewLeft(left);
      else renderBuildLeft(left);
    }
    renderCenter(name, document.getElementById("center-workspace"));
    if (name === "deck_review") {
      renderReviewCenter();
      renderReviewRight();
    } else {
      renderBuildCenter();
      renderBuildRight();
    }
    var tab = document.getElementById("tab-gallery");
    if (tab) tab.textContent = name === "deck_build" ? "草案" : "卡组";
    if (typeof KDIY.setCenterTab === "function") KDIY.setCenterTab("chat");
    return { mounted: true };
  }

  function setStatus(text) {
    var id = activePage() === "deck_build" ? "build-status" : "review-status";
    var node = document.getElementById(id);
    if (node) node.textContent = text;
    if (KDIY.setStatus) KDIY.setStatus(text);
  }

  function activePage() {
    return KDIY.getActiveMode ? KDIY.getActiveMode() : "";
  }

  function parseReview() {
    var input = document.getElementById("review-code");
    var code = input ? input.value.trim() : "";
    if (!code) { setStatus("先粘贴卡组代码或卡表"); return; }
    if (code.indexOf("%%") !== 0) {
      setStatus("优化页暂要求 KARDS %% 卡组代码；卡表可先解析但不能生成换卡建议。");
      return;
    }
    setStatus("解析中…");
    state.review.mode = document.getElementById("review-mode").value;
    state.review.style = document.getElementById("review-style").value;
    state.review.goal = document.getElementById("review-goal").value;
    state.review.originalCode = code;
    state.review.optimizedCode = code;
    state.review.code = code;
    post("/api/deck/review", { code: code, mode: state.review.mode, goal: state.review.goal })
      .then(function (payload) {
        state.review.code = code;
        state.review.originalCode = code;
        state.review.optimizedCode = code;
        state.review.originalPayload = payload;
        state.review.payload = payload;
        state.review.cards = payload.cards || [];
        state.review.suggestions = [];
        state.review.ai = null;
        state.review.aiPrevious = null;
        state.review.aiHistory = [];
        restoreAISession();
        renderReviewCenter();
        renderReviewRight();
        renderReviewLeft(document.getElementById("deck-left"));
        setStatus("已解析：" + payload.deck.total + " 张");
      })
      .catch(function (err) { setStatus("解析失败：" + err.message); });
  }

  function optimizeReview() {
    var st = state.review;
    if (!st.code) { setStatus("先解析卡组"); return; }
    st.busy = true;
    setStatus("计算确定性建议…");
    post("/api/deck/optimize", {
      code: st.code,
      mode: state.review.mode,
      goal: state.review.goal,
      style: state.review.style,
      max_changes: Number(document.getElementById("review-max").value || 2),
      constraints: {},
      limit: 5
    }).then(function (payload) {
      st.suggestions = payload.suggestions || [];
      st.busy = false;
      renderReviewLeft(document.getElementById("deck-left"));
      if (!st.suggestions.length) {
        setStatus("没有找到结构上更优的单卡替换（不等于无解）");
        if (KDIY.Chat && KDIY.Chat.pushBot) KDIY.Chat.pushBot("没有找到结构上更优的单卡替换；这不等于无解。");
      } else {
        setStatus("找到 " + st.suggestions.length + " 条建议，可在会话中应用");
        if (KDIY.Chat && KDIY.Chat.pushOptimizationChoices) {
          KDIY.Chat.pushOptimizationChoices(
            "已生成 " + st.suggestions.length + " 条多卡建议，点一条预览/应用：",
            st.suggestions
          );
        }
        if (payload.alternatives && payload.alternatives.length && KDIY.Chat && KDIY.Chat.pushBot) {
          KDIY.Chat.pushBot("备选首换：" + payload.alternatives.map(function (alt) {
            return alt.remove.name + " → " + alt.add.name
              + (alt.grade && alt.grade.letter ? "（" + alt.grade.letter + "）" : "");
          }).join("；"));
        }
      }
    }).catch(function (err) {
      st.busy = false;
      setStatus("优化失败：" + err.message);
    });
  }

  function loadPriorQueue() {
    return fetch("/api/ai/prior-queue", { cache: "no-store" })
      .then(function (response) { return response.json(); })
      .then(function (payload) {
        state.review.priorQueue = (payload && payload.items) || [];
        return state.review.priorQueue;
      })
      .catch(function () { return []; });
  }

  function saveAISession() {
    var st = state.review;
    if (!st.code || !st.ai) return;
    try {
      localStorage.setItem("kdiy.ai.session." + encodeURIComponent(st.code), JSON.stringify({
        ai: st.ai, previous: st.aiPrevious, history: st.aiHistory || []
      }));
    } catch (err) { /* storage may be disabled */ }
  }

  function restoreAISession() {
    var st = state.review;
    if (!st.code || st.ai) return;
    try {
      var saved = JSON.parse(localStorage.getItem("kdiy.ai.session." + encodeURIComponent(st.code)) || "null");
      if (saved && saved.ai) {
        st.ai = saved.ai;
        st.aiPrevious = saved.previous || null;
        st.aiHistory = saved.history || [];
      }
    } catch (err) { /* ignore malformed session */ }
  }

  function runAIReview(overrideCode) {
    var st = state.review;
    var targetCode = String(overrideCode || st.code || "");
    if (!targetCode) { setStatus("先导入卡组"); return; }
    if (st.aiBusy) return;
    if (overrideCode && st.ai && st.ai.status === "ok") st.aiPrevious = st.ai;
    st.aiBusy = true;
    st.ai = null;
    renderReviewLeft(document.getElementById("deck-left"));
    renderReviewRight();
    setStatus(overrideCode ? "AI 复评中…" : "AI 评审中…");
    var finalPayload = null;
    postStream("/api/ai/review/stream", {
      code: targetCode,
      mode: st.mode,
      goal: st.goal,
      question: st.goal || "请评审这套卡组，指出主轴、主要短板和最优先的 1-2 个换卡。"
    }, function (event) {
      if (event.type === "stage") {
        setStatus("AI：" + (event.stage === "evidence" ? "构建证据" :
          event.stage === "evidence_ready" ? "证据就绪" :
          event.stage === "model" ? "模型推理" : event.stage));
      } else if (event.type === "tool") {
        setStatus("AI 调用工具：" + event.tool);
      } else if (event.type === "final") {
        finalPayload = event.result;
      }
    }).then(function () {
      if (!finalPayload) throw new Error("AI 流没有返回最终结果");
      finalPayload.reviewed_code = targetCode;
      st.ai = finalPayload;
      st.aiBusy = false;
      saveAISession();
      renderReviewLeft(document.getElementById("deck-left"));
      renderReviewRight();
      setStatus(finalPayload.status === "ok" ? "AI 评审完成" : "AI 未完成，程序筛查仍可用");
      return loadPriorQueue().then(function () { renderReviewRight(); });
    }).catch(function (err) {
      st.ai = { status: "error", error: { code: "REQUEST_FAILED", message: err.message } };
      st.aiBusy = false;
      renderReviewLeft(document.getElementById("deck-left"));
      renderReviewRight();
      setStatus("AI 评审失败：" + err.message);
    });
  }

  function applySuggestion(index) {
    var item = (state.review.suggestions || [])[index];
    if (!item || !item.after_code) return;
    setStatus("预览建议 " + (index + 1) + "…");
    post("/api/deck/review", { code: item.after_code, mode: document.getElementById("review-mode").value })
      .then(function (payload) {
        state.review.code = item.after_code;
        state.review.optimizedCode = item.after_code;
        state.review.payload = payload;
        state.review.cards = payload.cards || [];
        renderReviewCenter();
        renderReviewRight();
        renderReviewLeft(document.getElementById("deck-left"));
        setStatus("已应用建议 " + (index + 1) + "；可继续优化或撤销（重新解析原代码）");
      })
      .catch(function (err) { setStatus("应用失败：" + err.message); });
  }

  function parseCore(text) {
    var parsed = KDIY.ModeDeck && KDIY.ModeDeck.parseList
      ? KDIY.ModeDeck.parseList(text || "") : { cards: [] };
    return (parsed.cards || []).map(function (card) {
      return { card_id: card.id, count: card.count };
    });
  }

  function runBuild() {
    var st = state.build;
    st.main = document.getElementById("build-main").value;
    st.ally = document.getElementById("build-ally").value;
    st.mode = document.getElementById("build-mode").value;
    st.style = document.getElementById("build-style").value;
    st.goal = document.getElementById("build-goal").value;
    st.core = document.getElementById("build-core").value;
    st.busy = true;
    setStatus("生成合法种子…");
    post("/api/deck/build", {
      main: st.main,
      ally: st.ally || null,
      mode: st.mode,
      style: st.style,
      goal: st.goal,
      core: parseCore(st.core),
      constraints: { inventory_policy: "ignore" }
    }).then(function (payload) {
      st.payload = payload;
      if (payload.status === "ok") {
        state.build.cards = payload.cards || [];
        renderBuildCenter();
        renderBuildRight();
        renderBuildLeft(document.getElementById("deck-left"));
        setStatus("已生成合法种子：" + (payload.code || "").slice(0, 24) + "…");
        if (KDIY.Chat && KDIY.Chat.pushBot) KDIY.Chat.pushBot("已生成合法种子；中栏「草案」可看矩阵，右栏可看说明。");
      } else {
        setStatus("生成失败：" + (payload.message || payload.status));
        renderBuildRight();
      }
    }).catch(function (err) {
      setStatus("生成失败：" + err.message);
    });
  }

  function optimizeCurrent() {
    if (activePage() === "deck_review") optimizeReview();
    else setStatus("请先切到卡组评审页");
  }

  KDIY.DeckPages = {
    render: render,
    optimizeCurrent: optimizeCurrent,
    parseReview: parseReview,
    buildCurrent: runBuild,
    suggestAxes: suggestAxes,
    rebuildAxis: rebuildAxis,
    applySuggestionFromChat: applySuggestion,
    openBuildInReview: openBuildInReview
  };

  KDIY.registerMode("deck_review", { label: "卡组评审", render: render });
  KDIY.registerMode("deck_build", { label: "智能组建", render: render });
})();
