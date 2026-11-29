/* 右栏单卡评析：内容、强度、使用方向、机制/实测、研发链。 */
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
    var n = Number(value);
    return isNaN(n) ? "?" : n.toFixed(digits === undefined ? 1 : digits);
  }

  function i18nLabel(group, value) {
    var i18n = typeof KDIY.getI18n === "function" ? KDIY.getI18n() : null;
    if (i18n && i18n[group] && i18n[group][value]) return i18n[group][value];
    return value ? String(value) : "未知";
  }

  var ROLE_LABEL = {
    removal: "解场/去除", draw: "补牌/资源", buff: "增益/站场", ramp: "跳费",
    pressure: "压制/进攻", defense: "防守", summon: "铺场", disruption: "干扰",
  };

  function rolesOf(record) {
    var roles = (record.roles || []).map(function (role) {
      return ROLE_LABEL[role] || role;
    });
    if (roles.length) return roles;
    var kw = (record.keywords || []).join(" ");
    if (kw.indexOf("guard") >= 0) roles.push("防守");
    if (kw.indexOf("blitz") >= 0 || kw.indexOf("ambush") >= 0) roles.push("节奏/进攻");
    if ((record.templates || []).indexOf("draw") >= 0) roles.push("补牌");
    if ((record.templates || []).some(function (t) { return String(t).indexOf("destroy") >= 0; })) {
      roles.push("解场");
    }
    if (record.chain_role === "research_base") roles.unshift("研发入口/选牌");
    if (record.chain_role === "research_stage") roles.unshift("研发阶段");
    if (record.chain_role === "product") roles.unshift("研发产物");
    return roles.length ? roles : ["功能牌"];
  }

  function directionText(roles) {
    var text = roles.join(" ");
    var out = [];
    if (text.indexOf("解场") >= 0) out.push("控制/中速");
    if (text.indexOf("补牌") >= 0) out.push("资源/组合技");
    if (text.indexOf("增益") >= 0) out.push("站场/中速");
    if (text.indexOf("跳费") >= 0) out.push("跳费/后期");
    if (text.indexOf("压制") >= 0 || text.indexOf("节奏") >= 0) out.push("快攻/节奏");
    if (text.indexOf("防守") >= 0) out.push("控制/防守");
    if (text.indexOf("研发") >= 0) out.push("研发/组合技");
    return out.length ? out.join("、") : "泛用/待定";
  }

  function usageText(record, roles) {
    var type = i18nLabel("types", record.type);
    var nation = i18nLabel("nations", record.nation);
    var cost = record.effective_cost === null || record.effective_cost === undefined
      ? record.cost : record.effective_cost;
    var kind = record.type === "order" || record.type === "countermeasure" ? "指令/反制" : "单位";
    var roleText = roles.join("、");
    return "这是一张 " + num(cost, 0) + (record.access_unpriced ? "K 牌面花费、取得成本待定的" : "K 的") + nation + type + "（" + kind + "），"
      + "主要承担「" + roleText + "」。"
      + (record.choice_value ? "它带抉择，适合按对局需要选分支。" : "")
      + (record.chain_role === "research_base" ? "它是研发链的根卡，适合作为后续产物的入口。" : "")
      + (record.chain_role === "product" ? "它是研发产物，强度要连同研发税一起看。" : "");
  }

  function chainTable(cards) {
    if (!cards || cards.length <= 1) return "";
    var rows = cards.map(function (card) {
      return "<tr><td>" + esc(card.name) + "</td><td>" + esc(roleLabel(card.chain_role)) + "</td>"
        + "<td>" + num(card.effective_cost, 0) + "K</td>"
        + "<td>" + (card.access_tax ? "+" + num(card.access_tax, 0) + "K" : "—") + "</td>"
        + "<td>" + (card.choice_value ? num(card.choice_value) : "—") + "</td>"
        + "<td>" + esc(card.band || "—") + "</td></tr>";
    }).join("");
    return '<section class="rv-block"><h3>研发链</h3>'
      + '<table class="review-table"><thead><tr><th>卡</th><th>角色</th><th>实际费用</th>'
      + '<th>额外</th><th>抉择</th><th>档位</th></tr></thead><tbody>' + rows + "</tbody></table>"
      + '<p class="muted">阶段卡不单独判档位；产物按累计费用；额外=实际−卡面。</p></section>';
  }

  var META_LABEL = {
    draw: "抽牌", damage: "伤害", grant_cp: "获得指挥点", heal: "治疗",
    buff: "增益", destroy: "消灭", summon: "召唤/加牌",
    grant_keyword: "授予关键词", discard: "弃牌", choice: "抉择",
    weather: "天气变化", mitigate: "持续减伤", forecast: "预报",
    weather_cost_discount: "天气牌减费", conditional_cost_discount: "天气条件减费",
    set_defense: "防御设为固定值",
    select_from_hand: "选择已有手牌",
  };

  function metaText(record) {
    var metas = record.meta_effects || [];
    if (!metas.length) return "未拆出元效果";
    return metas.map(function (meta) {
      return (META_LABEL[meta.verb] || meta.verb)
        + (meta.quantity === 0 && meta.uncalibrated ? "（数量待定）" : "×" + num(meta.quantity, 0))
        + (meta.uncalibrated ? "（未校准）" : "");
    }).join("、");
  }

  function derivativesHtml(derivatives) {
    if (!derivatives) return "";
    var lines = [];
    if (derivatives.direction_entry) {
      var label = ({ blue_sky: "蓝天", mist: "薄雾", gale: "狂风" })[derivatives.direction] || derivatives.direction;
      lines.push("<p>" + esc(label) + "：预报方向入口；不能打出，也不占卡组卡位。</p>");
    }
    (derivatives.events || []).forEach(function (event) {
      if (event.kind === "forecast") {
        var trigger = ({ on_deploy: "部署时", on_attack_hq: "攻击敌方总部后",
          on_move_frontline: "移至前线时", optional_choice: "抉择选预报时",
          on_play: "使用时", conditional: "条件触发时" })[event.trigger] || "条件触发时";
        lines.push("<p>预报天气：" + esc(trigger) + "；先选方向，2／4／6K 各随机展示 1 张，再三选一；下个友方回合抽牌后入手。共 "
          + esc(event.candidate_count) + " 个候选变体，一方一回合最多使用 1 张；不占构筑卡位。</p>");
        return;
      }
      var kind = ({ develop_counted: "开发具名牌", granted_develop: "授予开发能力",
        add_named: "生成具名牌", shuffle_or_add_deck: "加入卡组", transform: "转化",
        develop_named_pool: "具名候选开发", develop_catalog: "卡池筛选开发",
        random_add: "随机生成", state_dependent_copy_or_develop: "对局状态来源",
        unresolved_generation: "生成候选池待列举", copy_self: "复制本卡" })[event.kind] || event.kind;
      var destination = ({ hand: "手牌", board: "战场", deck: "卡组",
        owner_deck_top: "所选单位拥有者的卡组顶", unknown: "位置待核" })[event.destination] || event.destination;
      var selection = ({ random_one: "随机 1 张", show_three_choose_one: "随机展示 3 张后选 1 张",
        show_up_to_three_then_choose_one: "最多展示 3 张后选 1 张",
        uniform_random_one_simulator_assumption: "模拟器均匀随机 1 张（官方未核）",
        three_distinct_sum_to_cp_slots: "3 张不同牌、总费用受指挥点槽数限制",
        random_three_copies: "随机复制 3 张", random_one_copy: "随机复制 1 张",
        copy_one: "复制 1 张", copy_all: "复制全部" })[event.selection] || "";
      var condition = ({ friendly_commando_on_board: "场上有友方突击队",
        cp_slots: "三张总费用等于指挥点槽数",
        selected_target_is_air: "所选目标是空军" })[event.condition] || event.condition;
      var source = ({ enemy_revealed_cards: "敌方明牌", friendly_deck: "友方卡组",
        enemy_deck_orders: "敌方卡组中的指令", friendly_hand_orders: "友方手牌中的指令",
        unit_killed_by_this_card: "本卡消灭的单位", friendly_units_killed_this_turn: "本回合阵亡的友方单位",
        main_nation_air_from_deck: "按主国决定的空军池", selected_unit: "所选单位",
        enemy_deck: "敌方卡组" })[event.output_name] || event.output_name || "未指定";
      var resolution = event.resolution === "ambiguous_refused"
        ? "；同名 " + (event.candidate_ids || []).length + " 张，模拟器拒绝该具名开发，不能视为确定产物"
        : event.resolution === "missing" ? "；当前卡池无同名目标"
        : event.resolution === "simulator_assumption" ? "；基础版是模拟器假设，官方未核"
        : event.resolution === "pool_or_target_not_enumerated" ? "；候选池/目标未列举"
        : event.resolution === "state_required" ? "；具体候选依赖对局状态"
        : event.resolution === "catalog_filter" ? "；当前卡池符合筛选的候选 " + event.candidate_count + " 张（模拟器口径，官方未核）"
        : event.resolution === "named_pool" ? "；具名候选 " + event.candidate_count + " 张"
        : event.resolution === "partial_pool" ? "；部分具名候选在当前卡池缺失"
        : event.resolution === "delivery_conflict" ? "；卡文入卡组与模拟器保留额外手牌产物的口径未独立核实"
        : event.resolved_id ? "；按本项目取牌规则映射至 " + event.resolved_id : "";
      lines.push("<p>" + esc(kind) + "：" + esc(source) + " → "
        + esc(destination) + esc(resolution)
        + (selection ? "；" + esc(selection) : "")
        + (event.quantity ? "；每次 " + num(event.quantity, 0) + " 张" : "")
        + (condition ? "；条件 " + esc(condition) : "")
        + (event.output_cost_delta === "set_to_zero" ? "；产物费用设为 0" : "")
        + (event.output_play_cost !== null && event.output_play_cost !== undefined && event.destination === "hand"
          ? "；产物牌面花费 " + num(event.output_play_cost, 0) + "K" : "") + "。</p>");
    });
    var modifiers = derivatives.modifiers || [];
    if (modifiers.indexOf("forecast_observer") >= 0) lines.push("<p>友方预报时触发附加效果；频率取决于预报次数。</p>");
    if (modifiers.indexOf("weather_cost_modifier") >= 0) lines.push("<p>生成的天气牌可受费用修正影响。</p>");
    if (modifiers.indexOf("weather_payoff") >= 0) {
      var names = { sunny: "晴天", rain: "降雨", storm: "风暴" };
      lines.push("<p>天气条件：" + esc((derivatives.payoff_directions || []).map(function (d) { return names[d] || d; }).join("／"))
        + (derivatives.payoff_this_turn ? "（限本回合）" : "") + "。</p>");
    }
    lines.push('<p class="muted">衍生贡献未校准：须考虑候选池与选择、触发频率、入手时机、手牌/战场空间、产物使用费用及协同；这里不把产物整卡分数直接加到来源卡上。现有特效点数仍是粗先验。</p>');
    return '<section class="rv-block"><h3>衍生物与关联机制</h3>' + lines.join("") + "</section>";
  }

  function roleLabel(role) {
    return ({ research_base: "可独立研发卡", research_stage: "阶段卡", product: "产物" })[role] || "普通卡";
  }

  function readinessHtml(readiness) {
    var state = readiness || {};
    var verified = state.mechanism_status === "verified";
    var title = verified ? "模板机制已核实" : "模板机制待复核";
    if (state.mechanism_status === "unavailable") title = "评审索引需更新";
    var reasons = (state.reasons || []).map(function (reason) {
      return "<li>" + esc(reason) + "</li>";
    }).join("");
    var templates = (state.templates || []).map(function (item) {
      var status = item.review_status === "verified" ? "已核实" : "待复核";
      var source = item.classification === "fallback" ? "名称回退" :
        item.classification === "explicit" ? "显式分类" : "分类未知";
      return "<li>" + esc(item.template) + " · " + status + " · " + source
        + (item.field_gaps && item.field_gaps.length ? " · 缺 " + esc(item.field_gaps.join("/")) : "")
        + "</li>";
    }).join("");
    return '<section class="rv-block"><h3>评审状态</h3><p><b>' + title + '</b>；数值仅供筛查，尚未校准。</p>'
      + (reasons ? "<ul>" + reasons + "</ul>" : "")
      + (templates ? '<details><summary>查看逐模板依据（' + (state.templates || []).length
        + '）</summary><ul>' + templates + '</ul></details>' : "")
      + '</section>';
  }

  function theoryHtml(theory) {
    var state = theory || {};
    var label = state.status === "partial" ? "部分估值" :
      state.status === "assumed" ? "含假设的估值" : "已拆解的先验估值";
    return '<section class="rv-block"><h3>理论测评口径</h3><p><b>' + label
      + '</b>；仅用于同组设计筛查，未用实战结果校准。</p>'
      + (state.reasons || []).map(function (reason) { return '<p class="muted">' + esc(reason) + '</p>'; }).join('')
      + (state.unpriced_templates && state.unpriced_templates.length
        ? '<p>未量化：' + esc(state.unpriced_templates.join('、')) + '</p>' : '')
      + (state.assumed_templates && state.assumed_templates.length
        ? '<details><summary>默认假设（' + state.assumed_templates.length + '）</summary><p>'
          + esc(state.assumed_templates.join('、')) + '</p></details>' : '')
      + '</section>';
  }

  function substitutesHtml(subs) {
    var combos = (subs && subs.substitutes) || [];
    if (!combos.length) return "";
    var rows = combos.map(function (combo) {
      var names = combo.cards.map(function (card) {
        return esc(card.name) + "(" + num(card.cost, 0) + "K)";
      }).join(" + ");
      var covered = combo.meta_coverage === undefined
        ? combo.effect_coverage : combo.meta_coverage;
      var effect = covered === undefined ? "-" : Math.round((covered || 0) * 100) + "%";
      return "<tr><td>" + names + "</td><td>" + num(combo.cost, 0) + "K</td>"
        + "<td>" + Math.round((combo.coverage || 0) * 100) + "%</td><td>" + effect + "</td></tr>";
    }).join("");
    return '<section class="rv-block"><h3>功能拼凑（近似）</h3>'
      + '<table class="review-table"><thead><tr><th>可用组合</th><th>合计费用</th>'
      + '<th>类别覆盖</th><th>数量覆盖</th></tr></thead><tbody>' + rows + "</tbody></table>"
      + '<p class="muted">只按模板类别/角色近似，不考虑牌位、时机与条件；不是严格等价。</p></section>';
  }

  var cardHistory = [];
  var cardCurrent = null;
  var cardCurrentReview = null;

  function cardAIHtml(result, cardId) {
    if (!result) return '<button type="button" id="card-ai-run" class="btn-primary">AI 解读这张卡</button>'
      + '<p class="muted">读取卡文、元功能、先验和同组替代；不改评分。</p>';
    if (result.status === "error") {
      return '<p class="rv-warn">AI 不可用：' + esc((result.error && result.error.code) || "ERROR")
        + " · " + esc((result.error && result.error.message) || "未知错误") + "</p>"
        + '<button type="button" id="card-ai-run" class="btn-ghost">重试</button>';
    }
    var review = result.review || {};
    var prior = review.strength_prior || {};
    var alternatives = review.alternatives || [];
    var audits = review.prior_audit || [];
    return '<p class="rv-text"><b>' + esc(review.verdict || "") + "</b></p>"
      + '<p>' + esc(review.function_reading || "") + "</p>"
      + '<p class="muted">功能：' + esc((review.meta_functions || []).join("、") || "未标注")
      + " · 置信 " + esc(review.confidence || "low") + "</p>"
      + (review.context_fit ? '<p>卡组适配：' + esc(review.context_fit) + "</p>" : "")
      + '<p>先验：' + esc(prior.band || "?") + " / " + esc(prior.confidence || "?")
      + " / " + esc(prior.agreement || "?") + "</p>"
      + (prior.reason ? '<p class="muted">' + esc(prior.reason) + "</p>" : "")
      + (alternatives.length ? '<p>替代：' + alternatives.map(function (item) {
        return esc(item.card_id || "?") + (item.reason ? "（" + esc(item.reason) + "）" : "");
      }).join("；") + "</p>" : "")
      + (audits.length ? '<p class="muted">先验审计：' + audits.map(function (item) {
        return esc(item.card_id || "?") + "=" + esc(item.status || "?");
      }).join("、") + "（未写回）</p>" : "")
      + ((review.unverified || []).length ? '<p class="muted">未验证：'
        + esc((review.unverified || []).slice(0, 4).join("；")) + "</p>" : "")
      + '<button type="button" id="card-ai-rerun" class="btn-ghost">重新解读</button>'
      + '<div class="ai-followup"><div id="card-ai-followup-history"></div>'
      + '<div class="ai-followup-row"><input id="card-ai-followup-q" type="text" '
      + 'placeholder="追问这张卡…"><button type="button" id="card-ai-followup-run">追问</button></div></div>';
  }

  function post(url, body) {
    return fetch(url, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body || {})
    }).then(function (response) {
      return response.json().then(function (data) {
        if (!response.ok || data.status === "error") {
          throw new Error((data.error && (data.error.message || data.error.code)) || ("HTTP " + response.status));
        }
        return data;
      });
    });
  }

  function postStream(url, body, onEvent) {
    return fetch(url, {
      method: "POST", headers: { "Content-Type": "application/json" },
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
            try { onEvent(JSON.parse(line.slice(6))); } catch (err) { /* ignore */ }
          });
          return pump();
        });
      }
      return pump();
    });
  }

  function runCardAI(record) {
    var panel = document.getElementById("card-ai-panel");
    if (!panel || !record || !record.id) return;
    if (cardCurrent !== record.id) { cardCurrent = record.id; cardHistory = []; cardCurrentReview = null; }
    panel.innerHTML = '<p class="muted">AI 读取卡文/元功能…</p>';
    var finalResult = null;
    postStream("/api/ai/card/review/stream", {
      card_id: record.id,
      question: "请解释这张卡的功能、在卡组中的用法，并批判/补充现有先验。"
    }, function (event) {
      if (event.type === "stage") {
        panel.innerHTML = '<p class="muted">AI：' + esc(event.stage) + "</p>";
      } else if (event.type === "final") {
        finalResult = event.result;
      }
    }).then(function () {
      if (!finalResult) throw new Error("AI 流没有返回结果");
      cardCurrentReview = finalResult.review || null;
      panel.innerHTML = cardAIHtml(finalResult, record.id);
      bindCardAI(record);
      renderCardFollowup();
    }).catch(function (err) {
      panel.innerHTML = '<p class="rv-warn">AI 失败：' + esc(err.message) + "</p>"
        + '<button type="button" id="card-ai-run" class="btn-ghost">重试</button>';
      bindCardAI(record);
    });
  }

  function runCardFollowup(record, question) {
    var panel = document.getElementById("card-ai-panel");
    question = String(question || "").trim();
    if (!panel || !question || !record || !record.id) return;
    var last = cardCurrentReview;
    cardHistory.push({ role: "user", text: question });
    renderCardFollowup();
    post("/api/ai/card/review/followup", {
      card_id: record.id, question: question, review: last,
      history: cardHistory
    }).then(function (payload) {
      var text = payload.status === "ok" && payload.followup
        ? payload.followup.answer
        : "AI 追问失败：" + ((payload.error && payload.error.code) || "ERROR");
      cardHistory.push({ role: "assistant", text: text });
      renderCardFollowup();
    }).catch(function (err) {
      cardHistory.push({ role: "assistant", text: "AI 追问失败：" + err.message });
      renderCardFollowup();
    });
  }

  function renderCardFollowup() {
    var host = document.getElementById("card-ai-followup-history");
    if (!host) return;
    host.innerHTML = cardHistory.map(function (item) {
      return '<p class="ai-followup-' + esc(item.role) + '">'
        + esc(item.role === "user" ? "你：" : "AI：") + esc(item.text) + "</p>";
    }).join("");
  }

  function bindCardAI(record) {
    var run = document.getElementById("card-ai-run") || document.getElementById("card-ai-rerun");
    if (run) run.addEventListener("click", function () { runCardAI(record); });
    var followBtn = document.getElementById("card-ai-followup-run");
    var followInput = document.getElementById("card-ai-followup-q");
    if (followBtn && followInput) {
      followBtn.addEventListener("click", function () { runCardFollowup(record, followInput.value); });
      followInput.addEventListener("keydown", function (event) {
        if (event.key === "Enter") runCardFollowup(record, followInput.value);
      });
      renderCardFollowup();
    }
  }

  function render(record, chain, subs) {
    var host = document.getElementById("right-session");
    if (!host) return;
    var roles = rolesOf(record);
    var chainRoles = [];
    ((chain && chain.cards) || []).forEach(function (card) {
      if (card.id === record.id) return;
      rolesOf(card).forEach(function (role) {
        if (chainRoles.indexOf(role) < 0) chainRoles.push(role);
      });
    });
    var mergedRoles = roles.slice();
    chainRoles.forEach(function (role) {
      if (mergedRoles.indexOf(role) < 0) mergedRoles.push(role);
    });
    var keywords = (record.keywords || []).map(function (k) {
      var name = String(k).split(":")[0];
      return i18nLabel("keywords", name);
    });
    var templates = (record.templates || []).slice(0, 8);
    var probe = (record.dossier || {}).probe;
    var deck = record.deck || {};
    var derivatives = record.derivatives || null;
    var readiness = record.review_readiness || null;
    var theory = record.theory_review || {};
    var partial = theory.status === "partial";
    var weatherEntry = derivatives && derivatives.direction_entry;
    var confidence = theory.confidence || record.confidence || "low";
    var band = theory.band || record.band || "数据不足";
    var isUnit = record.type !== "order" && record.type !== "countermeasure";
    var chainHtml = chainTable(chain && chain.cards);
    var statLine = isUnit
      ? "攻击 " + (record.attack === null ? "?" : record.attack)
        + " / 防御 " + (record.defense === null ? "?" : record.defense)
        + (record.operation_cost ? " · 行动 " + record.operation_cost + "K" : "")
      : "非单位卡";
    var html = '<div id="review-panel" class="review-panel">'
      + '<header class="rv-head"><div class="rv-title">' + esc(record.name) + "</div>"
      + '<div class="rv-meta">' + (record.access_unpriced ? "牌面 " : "") + num(record.effective_cost, 0) + "K · "
      + esc(i18nLabel("nations", record.nation)) + " · " + esc(i18nLabel("types", record.type))
      + " · " + esc(i18nLabel("rarities", record.rarity))
      + (record.chain_role && record.chain_role !== "normal"
        ? ' · <span class="rv-role-tag">' + esc(roleLabel(record.chain_role)) + "</span>" : "")
      + "</div>"
      + '<div class="rv-stats">' + esc(statLine) + "</div>"
      + (record.effect ? '<p class="rv-text">' + esc(record.effect) + "</p>" : "")
      + "</header>"
      + readinessHtml(readiness)
      + theoryHtml(theory)
      + (weatherEntry ? '<section class="rv-block"><h3>强度解析</h3><p>天气方向入口不可打出；单卡占模、预算和残差不适用。</p></section>'
        : '<section class="rv-block"><h3>强度解析（未校准筛查）</h3>'
      + '<div class="rv-band rv-band-' + esc(String(band).replace(/\s+/g, "-")) + '">'
      + esc(band) + "</div>"
      + '<div class="rv-grid">'
      + "<div>身材 <b>" + num(record.stat_points) + "</b></div>"
      + "<div>关键词 <b>" + num(record.keyword_points) + "</b></div>"
      + "<div>特效 <b>" + num(record.effect_points) + "</b>"
      + (record.choice_value ? "（抉择 " + num(record.choice_value) + "）" : "") + "</div>"
      + "<div>" + (partial ? "已计入部分" : "总占模") + " <b>" + num(record.total_points) + "</b>"
      + (theory.interval ? " <span class=\"muted\">区间 " + num(theory.interval[0]) + "–" + num(theory.interval[1]) + "</span>" : "")
      + "</div>"
      + "<div>同组预算 <b>" + num(record.budget) + "</b></div>"
      + "<div>残差 <b>" + (partial ? "?" : (record.residual >= 0 ? "+" : "") + num(record.residual)) + "</b></div>"
      + "</div>"
      + (record.access_tax
        ? '<p class="muted">实际费用 ' + num(record.effective_cost, 0) + "K（额外获取 "
          + num(record.access_tax, 0) + "K）</p>" : "")
      + '<p class="muted">展示置信度 ' + esc(confidence) + "；先验占模参数未校准；这是同组效率筛查，不是实战强度结论。</p></section>")
      + (!record.collectible ? '<section class="rv-block"><h3>卡组维度</h3><p>非构筑卡不独立占卡位；副本、抽到率和卡组价值不适用。</p></section>'
        : '<section class="rv-block"><h3>卡组维度</h3>'
      + '<div class="rv-grid">'
      + '<div>副本上限 <b>' + num(deck.copy_limit, 0) + '</b></div>'
      + '<div>抽到率（前 8 回合） <b>' + Math.round((deck.draw_probability || 0) * 100) + '%</b></div>'
      + '<div>稳定性 <b>' + Math.round((deck.consistency || 0) * 100) + '%</b></div>'
      + '<div>卡位压缩（未校准） <b>' + num(deck.slots_saved) + '</b></div>'
      + '<div>卡位价值（未校准） <b>' + num(deck.slot_value) + '</b></div>'
      + '<div>卡组价值（未校准） <b>' + (partial ? '?' : num(deck.deck_value)) + '</b></div>'
      + '</div>'
      + '<p class="muted">副本上限来自稀有度；抽到率按 39 张卡组、起手 4 张、每回合抽 1 张估算；卡位压缩、卡位价值、时机惩罚与卡组价值均未校准。</p>'
      + '</section>')
      + (weatherEntry ? '<section class="rv-block"><h3>使用方向</h3><p>仅供预报选择方向；不作为可构筑或可使用的单卡评价。</p></section>'
        : '<section class="rv-block"><h3>使用方向</h3>'
      + '<div class="rv-chips">' + roles.map(function (r) {
        return '<span class="rv-chip">' + esc(r) + "</span>";
      }).join("") + "</div>"
      + "<p>" + esc(usageText(record, roles)) + "</p>"
      + (chainRoles.length
        ? '<p>整条链还能提供：' + esc(chainRoles.join("、")) + "</p>" : "")
      + '<p class="muted">适合方向：' + esc(directionText(mergedRoles)) + "</p></section>")
      + derivativesHtml(derivatives)
      + '<section class="rv-block"><h3>机制与实测</h3>'
      + '<p>关键词：' + (keywords.length ? esc(keywords.join("、")) : "无") + "</p>"
      + '<p>模板：' + (templates.length ? esc(templates.join("、")) : "未匹配") + "</p>"
      + '<p>元效果（价值未校准）：' + esc(metaText(record)) + "</p>"
      + '<p>实测：' + (probe
        ? (probe.ok ? "通过" : "未观察到") + " · " + esc(probe.summary || "")
        : '<span class="muted">未跑 L2 探针</span>') + "</p></section>"
      + chainHtml
      + '<section class="rv-block"><h3>AI 解读</h3><div id="card-ai-panel">'
      + cardAIHtml(null, record.id) + "</div></section>"
      + '<section class="rv-block"><h3>数据缺口</h3><ul>'
      + (record.unknown_templates && record.unknown_templates.length
        ? "<li>未量化模板：" + esc(record.unknown_templates.join("、")) + "</li>" : "")
      + (confidence === "low" ? "<li>置信度低：只用于筛查</li>" : "")
      + (!probe ? "<li>没有 L2 实测，行为判断可能不足</li>" : "")
      + "</ul></section></div>";
    host.innerHTML = html;
    bindCardAI(record);
    var title = document.querySelector("#right .col-title");
    if (title) title.textContent = "右栏：单卡评析";
  }

  function show(cardId) {
    var base = "/api/card/";
    Promise.all([
      fetch(base + "review?id=" + encodeURIComponent(cardId), { cache: "no-store" }).then(function (r) {
        if (!r.ok) throw new Error("HTTP " + r.status);
        return r.json();
      }),
      fetch(base + "chain?id=" + encodeURIComponent(cardId), { cache: "no-store" })
        .then(function (r) { return r.ok ? r.json() : { cards: [] }; })
        .catch(function () { return { cards: [] }; }),
      fetch(base + "substitutes?id=" + encodeURIComponent(cardId), { cache: "no-store" })
        .then(function (r) { return r.ok ? r.json() : { substitutes: [] }; })
        .catch(function () { return { substitutes: [] }; }),
    ]).then(function (results) {
      render(results[0], results[1], results[2]);
    }).catch(function () {
      /* 接口失败时保留原有右栏，不写占位 */
    });
  }

  KDIY.Review = { show: show };
})();
