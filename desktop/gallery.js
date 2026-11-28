/* 卡图（gallery）：展示卡组/单卡的卡面。
 *
 * 图片来源：desktop/data/cards-images.json（由 tools/mvp/export_card_images.py 从官方库导出），
 * 前端按 base + thumb 直接联网加载；加载失败显示占位框，不伪造卡图。
 */
(function () {
  "use strict";

  var KDIY = window.KDIY;
  if (!KDIY) return;

  var IMAGES_URL = "data/cards-images.json";
  var DERIVED_URL = "data/cards-derived.json";
  var PROXY = "https://1939.kardsdecker.com/img-proxy?url=";
  var imagesPromise = null;
  var derivedPromise = null;

  function loadImages() {
    if (imagesPromise) return imagesPromise;
    if (typeof KDIY.fetchJSON !== "function") return Promise.resolve(null);
    imagesPromise = KDIY.fetchJSON(IMAGES_URL).then(function (data) {
      return data && data.items ? data : null;
    }, function () { return null; });
    return imagesPromise;
  }

  function loadDerived() {
    if (derivedPromise) return derivedPromise;
    if (typeof KDIY.fetchJSON !== "function") return Promise.resolve(null);
    derivedPromise = KDIY.fetchJSON(DERIVED_URL).then(function (data) {
      return data && data.items ? data : null;
    }, function () { return null; });
    return derivedPromise;
  }

  function derivedHtml(data, sourceId, children) {
    var items = children.map(function (child) {
      return '<figure class="derived-item" data-zoom-id="' + esc(child.id) + '" data-zoom-name="'
        + esc(child.name) + '" title="' + esc(child.name) + '">'
        + imageTag(data, child, "thumb")
        + '<figcaption>' + esc(child.name) + "</figcaption></figure>";
    }).join("");
    return '<div class="derived-wrap"><div class="derived-title">可衍生</div>'
      + '<div class="derived-strip">' + items + "</div></div>";
  }

  function esc(value) {
    return String(value === null || value === undefined ? "" : value)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;")
      .replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }

  function urlFor(data, cardId) {
    var entry = data && data.items ? data.items[cardId] : null;
    if (!entry) return "";
    var base = data.base || "";
    /* 卡图页要的是"带名称/数值/特效"的整张卡面，不是纯原画缩略图 */
    var path = entry.image || entry.thumb || "";
    if (!path) return "";
    return path.indexOf("http") === 0 ? path : base + path;
  }

  function fullUrlFor(data, cardId) {
    var entry = data && data.items ? data.items[cardId] : null;
    if (!entry) return "";
    var base = data.base || "";
    var path = entry.image || entry.thumb || "";
    if (!path) return "";
    return path.indexOf("http") === 0 ? path : base + path;
  }

  function proxyUrl(url) {
    return PROXY + encodeURIComponent(url) + "&v=2";
  }

  function imageTag(data, card, size) {
    var src = size === "large" ? fullUrlFor(data, card.id) : urlFor(data, card.id);
    if (!src) {
      return '<div class="card-img-empty">无卡图</div>';
    }
    return '<img class="card-img card-img-' + (size || "thumb") + '" loading="lazy" alt="'
      + esc(card.name || card.id) + '" src="' + esc(src) + '" data-fallback="'
      + esc(proxyUrl(src)) + '">';
  }

  function bindFallback(root) {
    var imgs = root.querySelectorAll("img.card-img[data-fallback]");
    for (var i = 0; i < imgs.length; i++) {
      imgs[i].addEventListener("error", function (ev) {
        var img = ev.target;
        var fallback = img.getAttribute("data-fallback");
        if (fallback && img.src !== fallback) {
          img.removeAttribute("data-fallback");
          img.src = fallback;
          return;
        }
        var box = document.createElement("div");
        box.className = "card-img-empty";
        box.textContent = "卡图加载失败";
        if (img.parentNode) img.parentNode.replaceChild(box, img);
      });
    }
  }

  var lightbox = null;

  function ensureLightbox() {
    if (lightbox) return lightbox;
    lightbox = document.createElement("div");
    lightbox.id = "card-lightbox";
    lightbox.className = "card-lightbox";
    lightbox.setAttribute("hidden", "hidden");
    lightbox.innerHTML = '<div class="card-lightbox-box" role="dialog" aria-modal="true" '
      + 'aria-label="卡图放大">'
      + '<button type="button" class="card-lightbox-close" aria-label="关闭">×</button>'
      + '<div class="card-lightbox-body"></div></div>';
    lightbox.addEventListener("click", function (ev) {
      if (ev.target === lightbox || ev.target.classList.contains("card-lightbox-close")) {
        closeLightbox();
      }
    });
    document.body.appendChild(lightbox);
    document.addEventListener("keydown", function (ev) {
      if (ev.key === "Escape") closeLightbox();
    });
    return lightbox;
  }

  function openLightbox(data, cardId, name) {
    var box = ensureLightbox();
    var body = box.querySelector(".card-lightbox-body");
    body.innerHTML = imageTag(data, { id: cardId, name: name || cardId }, "large")
      + '<div class="card-lightbox-caption">' + esc(name || cardId) + "</div>";
    bindFallback(body);
    box.removeAttribute("hidden");
  }

  function closeLightbox() {
    if (lightbox) lightbox.setAttribute("hidden", "hidden");
  }

  function bindZoom(root, data) {
    root.addEventListener("click", function (ev) {
      var target = ev.target.closest ? ev.target.closest("[data-zoom-id]") : null;
      if (!target) return;
      ev.preventDefault();
      var id = target.getAttribute("data-zoom-id");
      var name = target.getAttribute("data-zoom-name") || "";
      if (id) openLightbox(data, id, name);
    });
  }

  function bindSwap(root, data) {
    root.addEventListener("click", function (ev) {
      var row = ev.target.closest ? ev.target.closest("[data-swap-id]") : null;
      if (!row) return;
      var id = row.getAttribute("data-swap-id");
      var name = row.getAttribute("data-swap-name") || id;
      var main = root.querySelector(".gallery-main");
      if (!main || !id) return;
      var src = fullUrlFor(data, id);
      var img = main.querySelector("img.card-img");
      if (img && src) {
        img.src = src;
        img.alt = name;
        img.setAttribute("data-fallback", proxyUrl(src));
      }
      main.setAttribute("data-main-id", id);
      main.setAttribute("data-main-name", name);
      var caption = main.querySelector("figcaption");
      if (caption) caption.textContent = name;
      var workspace = root.closest(".center-workspace") || document.getElementById("center-workspace");
      if (workspace) workspace.scrollTop = 0;
      var rows = root.querySelectorAll(".related-row");
      for (var i = 0; i < rows.length; i++) {
        rows[i].classList.toggle("is-active", rows[i] === row);
      }
      bindFallback(main);
    });
  }

  function bindSelect(root) {
    root.addEventListener("click", function (ev) {
      var card = ev.target.closest ? ev.target.closest("[data-card-id]") : null;
      if (!card) return;
      var id = card.getAttribute("data-card-id");
      if (id && typeof KDIY.selectCard === "function") KDIY.selectCard(id);
    });
  }

  /* 卡组：4×10 密集矩阵（39 张逐副本 + 总部占位/卡图） */
  function renderDeck(root, cards, options) {
    var opts = options || {};
    loadImages().then(function (data) {
      var wall = root.querySelector(opts.galleryId ? "#" + opts.galleryId : "#deck-gallery");
      if (!wall) return;
      if (!cards || !cards.length) {
        wall.innerHTML = '<p class="muted">解析卡组后，这里按 4×10 显示每张卡的卡图。</p>';
        return;
      }
      var expanded = [];
      cards.forEach(function (entry) {
        var count = Math.max(1, Number(entry.count) || 1);
        for (var i = 0; i < count; i++) expanded.push(entry);
      });
      expanded.sort(function (a, b) {
        var ca = Number((a.card || a).cost), cb = Number((b.card || b).cost);
        if (isNaN(ca)) ca = 99;
        if (isNaN(cb)) cb = 99;
        if (ca !== cb) return ca - cb;
        return String((a.card || a).name || a.id).localeCompare(String((b.card || b).name || b.id), "zh");
      });
      var cells = expanded.map(function (entry) {
        var card = entry.card || entry;
        var id = entry.id || card.id;
        return '<figure class="gallery-item" data-card-id="' + esc(id) + '" title="'
          + esc(card.name || id) + '">'
          + imageTag(data, { id: id, name: card.name }, "thumb") + "</figure>";
      });
      var hq = String(opts.hq || "").trim();
      if (hq) {
        cells.push('<figure class="gallery-item gallery-hq" title="总部 ' + esc(hq) + '">'
          + '<div class="card-img-empty">总部<br>' + esc(hq) + "</div></figure>");
      }
      wall.innerHTML = '<div class="gallery-grid deck-matrix">' + cells.join("") + "</div>";
      bindFallback(wall);
      if (opts.selectable !== false) bindSelect(wall);
      if (!opts.silent) {
        KDIY.setStatus("卡图：" + expanded.length + " 张"
          + (hq ? " + 总部" : "") + "（4×10）");
      }
    });
  }

  /* 左栏卡组清单：缩略卡图 + 名称 + 费用 + 数量 */
  function renderDeckList(container, cards, options) {
    var opts = options || {};
    if (!container) return;
    var head = document.getElementById("deck-left-head");
    loadImages().then(function (data) {
      if (!cards || !cards.length) {
        container.innerHTML = '<p class="muted">解析卡组后，这里显示这套牌。</p>';
        if (head) head.textContent = "还没有解析卡组";
        return;
      }
      var rows = cards.slice().sort(function (a, b) {
        var ca = Number((a.card || a).cost), cb = Number((b.card || b).cost);
        if (isNaN(ca)) ca = 99;
        if (isNaN(cb)) cb = 99;
        if (ca !== cb) return ca - cb;
        return String((a.card || a).name || a.id).localeCompare(String((b.card || b).name || b.id), "zh");
      });
      container.innerHTML = rows.map(function (entry) {
        var card = entry.card || entry;
        var id = entry.id || card.id;
        return '<div class="deck-left-row" data-card-id="' + esc(id) + '" title="'
          + esc(card.name || id) + '">'
          + imageTag(data, { id: id, name: card.name }, "thumb")
          + '<span class="dl-name">' + esc(card.name || id) + "</span>"
          + '<span class="dl-cost">' + (card.cost === null || card.cost === undefined ? "-" : card.cost) + "</span>"
          + '<span class="dl-count">×' + (entry.count || 1) + "</span></div>";
      }).join("");
      bindFallback(container);
      bindSelect(container);
      if (head) {
        var labelNation = function (value) {
          return (KDIY.cardsMode && typeof KDIY.cardsMode.label === "function")
            ? KDIY.cardsMode.label("nation", value) : value;
        };
        var total = opts.total || rows.reduce(function (sum, c) { return sum + (Number(c.count) || 0); }, 0);
        var mean = opts.meanCost === null || opts.meanCost === undefined ? "?" : opts.meanCost;
        head.textContent = (opts.name || "当前卡组") + "：" + total + " 张 / " + rows.length
          + " 种 · 均费 " + mean + (opts.main ? " · 主" + labelNation(opts.main) : "")
          + (opts.ally ? " / 盟" + labelNation(opts.ally) : "");
      }
    });
  }

  /* 单卡：上面大图（根卡），下面列表（根卡 + 可衍生链）；点任意图只放大，不切换 */
  function collectRelated(rootId, name, map, extra) {
    var items = [{ id: rootId, name: name || rootId, kind: "root" }];
    if (extra) items = items.concat(extra);
    var seen = {};
    seen[rootId] = true;
    (extra || []).forEach(function (item) { seen[item.id] = true; });
    var queue = [rootId];
    while (queue.length) {
      var id = queue.shift();
      var children = (map && map.items && map.items[id]) || [];
      children.forEach(function (child) {
        if (seen[child.id]) return;
        seen[child.id] = true;
        items.push({ id: child.id, name: child.name, kind: "derived" });
        queue.push(child.id);
      });
    }
    return items;
  }

  function relatedRow(data, item) {
    var badge = item.kind === "root" ? "主卡"
      : item.kind === "veteran" ? "老兵形态"
        : item.kind === "base" ? "基础形态" : "可衍生";
    return '<div class="related-row" data-swap-id="' + esc(item.id) + '" data-swap-name="'
      + esc(item.name) + '" data-kind="' + esc(item.kind) + '" title="' + esc(item.name) + '">'
      + imageTag(data, { id: item.id, name: item.name }, "thumb")
      + '<span class="related-name">' + esc(item.name) + "</span>"
      + '<span class="related-badge">' + esc(badge) + "</span></div>";
  }

  function renderCard(root, cardId, name) {
    loadImages().then(function (data) {
      var wall = root.querySelector("#gallery-single") || root;
      loadDerived().then(function (map) {
        var items = collectRelated(cardId, name, map, []);
        wall.innerHTML = '<figure class="gallery-main" data-main-id="' + esc(cardId)
          + '" data-main-name="' + esc(name || cardId) + '">'
          + imageTag(data, { id: cardId, name: name || cardId }, "large")
          + '<figcaption>' + esc(name || cardId) + "</figcaption></figure>"
          + '<div class="related-wrap"><div class="related-title">这张卡与可衍生（'
          + items.length + '）</div><div class="related-list">'
          + items.map(function (item) { return relatedRow(data, item); }).join("")
          + '</div></div><p class="gallery-hint">点下面列表项，换上方大图。</p>';
        bindFallback(wall);
        bindSwap(wall, data);
      });
    });
  }

  function renderVeteranCard(root, base, vet) {
    loadImages().then(function (data) {
      var wall = root.querySelector("#gallery-single") || root;
      loadDerived().then(function (map) {
        var items = collectRelated(base.id, base.name, map, [
          { id: vet.id, name: vet.name, kind: "veteran" },
        ]);
        wall.innerHTML = '<figure class="gallery-main" data-main-id="' + esc(base.id)
          + '" data-main-name="' + esc(base.name) + '">'
          + imageTag(data, { id: base.id, name: base.name }, "large")
          + '<figcaption>' + esc(base.name) + "</figcaption></figure>"
          + '<div class="related-wrap"><div class="related-title">这张卡与可衍生（'
          + items.length + '）</div><div class="related-list">'
          + items.map(function (item) { return relatedRow(data, item); }).join("")
          + '</div></div><p class="gallery-hint">点下面列表项，换上方大图。</p>';
        bindFallback(wall);
        bindSwap(wall, data);
      });
    });
  }

  function renderHint(root, text) {
    loadImages().then(function (data) {
      var wall = root.querySelector("#gallery-hint") || root;
      var sample = data && data.total ? "（卡图库 " + data.total + " 张）" : "";
      wall.innerHTML = '<p class="muted">' + esc(text) + sample + "</p>";
    });
  }

  KDIY.Gallery = {
    load: loadImages,
    renderDeck: renderDeck,
    renderDeckList: renderDeckList,
    renderCard: renderCard,
    renderVeteranCard: renderVeteranCard,
    renderHint: renderHint,
    urlFor: urlFor
  };
})();
