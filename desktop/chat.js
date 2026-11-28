/* 会话面板（本地解析，未接 AI）。
 *
 * 现在能做到的（都是真实执行，不是假回执）：
 *   - 说包名/类型/国家/费用 → 设置左栏筛选并刷新卡牌库（与 SQL 对账的口径一致）
 *   - 说「看 <卡名>」→ 右栏打开该卡的具体信息
 *   - 说「重置」→ 清空筛选
 *
 * 明确边界：这里没有语言模型，只做本地词表 + 规则解析；解析不了会直说没听懂，
 * 不会编造回答。接 AI 的接口留在 KDIY.Chat.reply(text, opts) 里（后续替换解析层即可）。
 */
(function () {
  "use strict";

  var KDIY = window.KDIY;
  if (!KDIY) return;

  var MAX_MESSAGES = 100;
  var logEl = null;
  var inputEl = null;
  var formEl = null;

  function now() {
    return new Date().toLocaleTimeString("zh-CN", { hour12: false });
  }

  function push(role, text) {
    if (!logEl) return null;
    var wrap = document.createElement("div");
    wrap.className = "chat-msg " + (role === "user" ? "chat-user" : "chat-bot");
    wrap.setAttribute("data-role", role === "user" ? "user-msg" : "bot-msg");
    var meta = document.createElement("div");
    meta.className = "chat-meta";
    meta.textContent = (role === "user" ? "你" : "解析") + " · " + now();
    var body = document.createElement("div");
    body.className = "chat-text";
    body.textContent = text;
    wrap.appendChild(meta);
    wrap.appendChild(body);
    logEl.appendChild(wrap);
    while (logEl.children.length > MAX_MESSAGES) logEl.removeChild(logEl.firstChild);
    logEl.scrollTop = logEl.scrollHeight;
    return wrap;
  }

  function pushAxisChoices(text, choices) {
    var wrap = push("bot", text);
    if (!wrap) return;
    var body = wrap.querySelector(".chat-text");
    var box = document.createElement("div");
    box.className = "chat-choices";
    (choices || []).forEach(function (choice) {
      var button = document.createElement("button");
      button.type = "button";
      button.className = "chat-choice";
      button.textContent = (choice.operation || "修改") + " " + (choice.label || choice.axis)
        + " " + choice.before + "→" + choice.after;
      button.addEventListener("click", function () {
        if (KDIY.DeckPages && KDIY.DeckPages.rebuildAxis) {
          KDIY.DeckPages.rebuildAxis(choice.axis);
        }
      });
      box.appendChild(button);
    });
    body.appendChild(box);
  }

  function pushOptimizationChoices(text, items) {
    var wrap = push("bot", text);
    if (!wrap) return;
    var body = wrap.querySelector(".chat-text");
    var box = document.createElement("div");
    box.className = "chat-choices";
    (items || []).forEach(function (item, index) {
      var button = document.createElement("button");
      button.type = "button";
      button.className = "chat-choice";
      var count = (item.changes || []).length || 1;
      var review = item.deck_review || {};
      var grade = review.grade_after || review.grade || {};
      button.textContent = "建议 " + (index + 1) + " · " + count + " 处 · Δ" + item.delta
        + (grade.letter ? " · 评级 " + grade.letter : "");
      button.addEventListener("click", function () {
        if (KDIY.DeckPages && KDIY.DeckPages.applySuggestionFromChat) {
          KDIY.DeckPages.applySuggestionFromChat(index);
        }
      });
      box.appendChild(button);
    });
    body.appendChild(box);
  }

  function pushAxisResult(text, onApply, applyLabel) {
    var wrap = push("bot", text);
    if (!wrap) return;
    var body = wrap.querySelector(".chat-text");
    var button = document.createElement("button");
    button.type = "button";
    button.className = "chat-choice";
    button.textContent = applyLabel || "应用";
    button.addEventListener("click", onApply);
    body.appendChild(button);
  }

  function i18n() {
    return (KDIY.cardsMode && typeof KDIY.cardsMode.i18n === "function")
      ? KDIY.cardsMode.i18n() : null;
  }

  function aliasPairs(group) {
    var dict = i18n();
    var table = dict && dict[group];
    var pairs = [];
    if (table && typeof table === "object") {
      Object.keys(table).forEach(function (key) {
        pairs.push([String(key), String(table[key])]);
      });
    }
    return pairs;
  }

  function matchGroup(text, group, extra) {
    var low = text.toLowerCase();
    var pairs = aliasPairs(group).concat(extra || []);
    for (var i = 0; i < pairs.length; i++) {
      var key = pairs[i][0];
      var label = pairs[i][1];
      if (!key && !label) continue;
      if ((key && low.indexOf(String(key).toLowerCase()) >= 0)
        || (label && text.indexOf(label) >= 0)) {
        return key;
      }
    }
    return "";
  }

  function parseCost(text) {
    var match = /费用\s*(<=|>=|<|>|=)?\s*(\d+(?:\.\d+)?)/.exec(text);
    if (match) return (match[1] || "=") + match[2];
    match = /(\d+(?:\.\d+)?)\s*费/.exec(text);
    if (match) return "=" + match[1];
    match = /(<=|>=|<|>)\s*(\d+(?:\.\d+)?)/.exec(text);
    if (match) return match[1] + match[2];
    return "";
  }

  function parse(text) {
    var raw = String(text || "").trim();
    var out = { reset: false, detail: "", filters: null, cost: "" };
    if (!raw) return out;
    if (/^(重置|清空|清除|全部|reset|clear)$/i.test(raw)) {
      out.reset = true;
      return out;
    }
    var detail = /(?:看|详情|打开|查)\s*[「"'《]?([^\s「」"'》]+)/.exec(raw);
    if (detail && detail[1] && !/^(全部|卡牌库|列表)$/.test(detail[1])) {
      out.detail = detail[1];
    }
    var filters = {};
    var set = matchGroup(raw, "sets");
    if (set) filters.set = set;
    var type = matchGroup(raw, "types");
    if (type) filters.type = type;
    var nation = matchGroup(raw, "nations");
    if (nation) filters.nation = nation;
    var cost = parseCost(raw);
    if (cost) {
      filters.cost = cost;
      out.cost = cost;
    }
    if (Object.keys(filters).length) out.filters = filters;
    return out;
  }

  function describe(filters, result) {
    var bits = [];
    /* fieldLabel 的键是字段名（set/type/nation），不是 i18n 组名 */
    var label = function (field, value) {
      return (KDIY.cardsMode && typeof KDIY.cardsMode.label === "function")
        ? KDIY.cardsMode.label(field, value) : value;
    };
    if (filters.set) bits.push("卡包=" + label("set", filters.set));
    if (filters.type) bits.push("类型=" + label("type", filters.type));
    if (filters.nation) bits.push("国家=" + label("nation", filters.nation));
    if (filters.cost) bits.push("费用" + ("=<>!".indexOf(filters.cost[0]) >= 0 ? "" : "=") + filters.cost);
    var head = bits.length ? "已设置 " + bits.join("、") : "未改筛选";
    if (!result) return head + "。";
    if (!result.ready) return head + "；卡牌库还在加载，稍等一下。";
    return head + "；卡牌库命中 " + result.count + " / " + result.total + " 张（右栏为具体信息）。";
  }

  function applyFilters(filters, attempt) {
    attempt = attempt || 0;
    var mode = KDIY.cardsMode;
    if (!mode || typeof mode.applyFilters !== "function") {
      push("bot", "卡牌库脚本未就绪，暂时不能按会话筛选。");
      return null;
    }
    var result = mode.applyFilters(filters);
    if (result && result.ready) return result;
    if (attempt < 8) {
      /* 索引还在拉：最多等 ~3 秒再重试，避免用户刚打开就说需求时落空 */
      setTimeout(function () { applyFilters(filters, attempt + 1); }, 400);
      return result;
    }
    push("bot", "卡牌库加载失败或超时，筛选没有生效。");
    return result;
  }

  function lookupIndex(callback) {
    var index = KDIY.getCardsIndex && KDIY.getCardsIndex();
    if (index && index.items) {
      callback(index);
      return;
    }
    if (typeof KDIY.fetchJSON !== "function") {
      callback(null);
      return;
    }
    KDIY.fetchJSON("data/cards-index.json").then(function (data) {
      callback(data && data.items ? data : null);
    }, function () { callback(null); });
  }

  function openDetail(nameOrId) {
    lookupIndex(function (index) {
      if (!index) {
        push("bot", "卡牌索引还没加载好，稍后再试「看 " + nameOrId + "」。");
        return;
      }
      var needle = String(nameOrId).toLowerCase();
      var hit = index.items.filter(function (card) {
        return String(card.name || "").toLowerCase().indexOf(needle) >= 0
          || String(card.id || "").toLowerCase().indexOf(needle) >= 0;
      })[0];
      if (!hit) {
        push("bot", "没找到「" + nameOrId + "」。可以给更完整的卡名，或说卡包/类型/国家来筛选。");
        return;
      }
      if (typeof KDIY.selectCard !== "function") {
        push("bot", "选卡功能未就绪（shell.js 未加载）。");
        return;
      }
      KDIY.selectCard(hit.id);
      push("bot", "已打开「" + (hit.name || hit.id) + "」的具体信息（右栏）。");
    });
  }

  /* ---------------- 真 AI（DSH 会话，只读） ---------------- */
  var AI_SESSION_KEY = "kdiy.chat.session";

  function storeSession(sessionId) {
    try { localStorage.setItem(AI_SESSION_KEY, String(sessionId || "")); } catch (e) { /* 无视 */ }
  }

  function aiSessionId() {
    var value = "";
    try { value = localStorage.getItem(AI_SESSION_KEY) || ""; } catch (e) { /* 无视 */ }
    if (!value) {
      value = "kdiy-chat-" + Date.now().toString(36) + Math.random().toString(36).slice(2, 8);
      storeSession(value);
    }
    return value;
  }

  function aiFilters() {
    var mode = KDIY.cardsMode;
    var state = mode && mode.state ? mode.state : {};
    return {
      set: state.set || "",
      type: state.type || "",
      nation: state.nation || "",
      cost: state.cost || ""
    };
  }

  function askAI(text) {
    var bubble = push("bot", "正在问 AI（DSH 会话，只读）…");
    if (!bubble) return;
    var body = bubble.querySelector(".chat-text");
    var answer = "";
    var done = false;

    function fail(message) {
      if (done) return;
      done = true;
      bubble.className = "chat-msg chat-bot chat-error";
      body.textContent = "AI 不可用：" + message
        + "\n（本地指令仍可用：「基础 步兵」「看 <卡名>」「重置」）";
    }

    fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: text, session: aiSessionId(), filters: aiFilters() })
    }).then(function (response) {
      if (!response.ok) {
        return response.json().catch(function () { return {}; }).then(function (data) {
          throw new Error((data && (data.message || data.code)) || ("HTTP " + response.status));
        });
      }
      if (!response.body || !response.body.getReader) {
        throw new Error("当前浏览器不支持流式读取");
      }
      var reader = response.body.getReader();
      var decoder = new TextDecoder();
      var buffer = "";

      function pump() {
        return reader.read().then(function (step) {
          if (step.done) {
            if (!done) {
              done = true;
              body.textContent = answer || "（AI 没有返回内容）";
            }
            return;
          }
          buffer += decoder.decode(step.value, { stream: true });
          var index;
          while ((index = buffer.indexOf("\n")) >= 0) {
            var line = buffer.slice(0, index).trim();
            buffer = buffer.slice(index + 1);
            if (!line) continue;
            var event;
            try { event = JSON.parse(line); } catch (e) { continue; }
            if (event.type === "delta") {
              answer += event.text || "";
              body.textContent = answer;
            } else if (event.type === "final") {
              answer = event.response || answer;
              body.textContent = answer;
              if (event.session_id) storeSession(event.session_id);
            } else if (event.type === "error") {
              fail(event.message || event.code || "未知错误");
            }
          }
          return pump();
        });
      }
      return pump();
    }).catch(function (err) {
      fail(err && err.message ? err.message : String(err));
    });
  }

  function isQuestion(text) {
    return /[?？]/.test(text)
      || /(哪些|什么|多少|怎么|为什么|如何|推荐|比较|区别|是不是|有没有|吗)/.test(text);
  }

  function handle(raw) {
    var text = String(raw || "").trim();
    if (!text) return;
    push("user", text);
    var active = KDIY.getActiveMode ? KDIY.getActiveMode() : "";
    if (KDIY.DeckPages && active === "deck_review" && /(轴重构|推荐.*轴|换轴|改轴|轴替换)/.test(text)) {
      push("bot", "正在根据目标/风格评估可选轴，稍后在会话里给出可选轴和方案。");
      KDIY.DeckPages.suggestAxes();
      return;
    }
    if (KDIY.DeckPages && active === "deck_review" && /(优化|换卡|改卡)/.test(text)) {
      push("bot", "开始计算确定性换卡建议，结果在左栏「建议」里；应用前只预览。");
      KDIY.DeckPages.optimizeCurrent();
      return;
    }
    if (KDIY.DeckPages && active === "deck_build" && /(组建|生成|组一套|组卡)/.test(text)) {
      push("bot", "开始生成合法种子，结果在中栏「草案」和右栏「组建说明」。");
      KDIY.DeckPages.buildCurrent();
      return;
    }
    var intent = parse(text);
    if (intent.reset) {
      var cleared = applyFilters({ set: "", type: "", nation: "", cost: "" });
      push("bot", "已清空筛选：" + (cleared && cleared.ready
        ? "卡牌库显示全部 " + cleared.total + " 张。"
        : "卡牌库重新加载中。"));
      return;
    }
    if (intent.detail) {
      openDetail(intent.detail);
      if (isQuestion(text)) askAI(text);
      return;
    }
    if (intent.filters) {
      var result = applyFilters(intent.filters);
      push("bot", describe(intent.filters, result));
      /* 既是筛选又是提问：先把列表筛出来，再让 AI 基于同样上下文回答 */
      if (isQuestion(text)) askAI(text);
      return;
    }
    /* 本地指令没命中：交给 DSH 会话的只读 AI 回答 */
    askAI(text);
  }

  function init() {
    logEl = document.getElementById("chat-log");
    inputEl = document.getElementById("chat-input");
    formEl = document.getElementById("chat-form");
    if (!logEl || !inputEl || !formEl) return;
    formEl.addEventListener("submit", function (ev) {
      ev.preventDefault();
      var text = inputEl.value;
      inputEl.value = "";
      handle(text);
      inputEl.focus();
    });
    push("bot", "会话：说「基础 步兵」「看 <卡名>」「重置」直接执行；其它问题交给 DSH 会话的真 AI（只读，不会改文件）。");
    KDIY.Chat = {
      send: handle,
      parse: parse,
      askAI: askAI,
      clear: function () { if (logEl) logEl.innerHTML = ""; },
      pushBot: function (text) { push("bot", text); },
      pushAxisChoices: pushAxisChoices,
      pushAxisResult: pushAxisResult,
      pushOptimizationChoices: pushOptimizationChoices,
      count: function () { return logEl ? logEl.children.length : 0; }
    };
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
