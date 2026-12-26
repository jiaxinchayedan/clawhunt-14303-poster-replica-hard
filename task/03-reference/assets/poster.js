/* 栎夏音乐节海报复刻（虚构）：按 src/poster-data.js 的标注表定位七个图层并按层叠顺序叠放，
   渲染票种表，处理场次切换与辅助线开关。零依赖，不发任何请求。 */
(function () {
  'use strict';

  var data = window.POSTER_DATA;
  if (!data) {
    return;
  }

  var SVG_NS = 'http://www.w3.org/2000/svg';
  var artboard = document.getElementById('artboard');
  var sessionBox = document.getElementById('session-buttons');
  var guideToggle = document.getElementById('guide-toggle');
  var state = { session: data.sessions[0].id };

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) {
      node.className = className;
    }
    if (text !== undefined) {
      node.textContent = text;
    }
    return node;
  }

  function sessionById(id) {
    for (var i = 0; i < data.sessions.length; i++) {
      if (data.sessions[i].id === id) {
        return data.sessions[i];
      }
    }
    return data.sessions[0];
  }

  function placeBox(node, bbox) {
    node.style.left = bbox.x + 'px';
    node.style.top = bbox.y + 'px';
    node.style.width = bbox.w + 'px';
    node.style.height = bbox.h + 'px';
  }

  function buildLayer(layer) {
    var node = el('div', 'layer layer--' + layer.id);
    node.dataset.layerId = layer.id;
    node.dataset.layerName = layer.name;
    placeBox(node, layer.bbox);
    node.style.zIndex = String(layer.order);
    // 带 points 的图层（斜切色块）只由 <polygon> 呈现，图层自身不铺底色
    if (layer.fill && !layer.points) {
      node.style.backgroundColor = layer.fill;
    }
    if (layer.color) {
      node.style.color = layer.color;
    }
    if (layer.fontSize) {
      node.style.fontSize = layer.fontSize + 'px';
    }
    if (layer.soldOutColor) {
      node.style.setProperty('--sold-out', layer.soldOutColor);
    }
    return node;
  }

  function buildSlash(layer) {
    var svg = document.createElementNS(SVG_NS, 'svg');
    var polygon = document.createElementNS(SVG_NS, 'polygon');
    var points = layer.points.map(function (p) {
      return (p[0] - layer.bbox.x) + ',' + (p[1] - layer.bbox.y);
    });
    svg.setAttribute('width', String(layer.bbox.w));
    svg.setAttribute('height', String(layer.bbox.h));
    svg.setAttribute('viewBox', '0 0 ' + layer.bbox.w + ' ' + layer.bbox.h);
    svg.setAttribute('aria-hidden', 'true');
    polygon.setAttribute('points', points.join(' '));
    polygon.setAttribute('fill', layer.fill);
    svg.appendChild(polygon);
    return svg;
  }

  function buildLayers() {
    var byId = {};
    data.layers.forEach(function (layer) {
      byId[layer.id] = buildLayer(layer);
    });

    byId.slash.appendChild(buildSlash(layerById(data.layers, 'slash')));

    var titleTag = el('div', 'title__tag', data.sessions[0].titleTag);
    titleTag.id = 'title-tag';
    byId.title.appendChild(el('div', 'title__main', data.texts.title));
    byId.title.appendChild(titleTag);

    byId.subtitle.appendChild(el('span', 'subtitle__text', data.texts.subtitle));

    var dateVenue = el('span', 'infobar__text', data.sessions[0].dateVenue);
    dateVenue.id = 'date-venue';
    byId.infobar.appendChild(dateVenue);

    var rows = el('div', 'tiers__rows');
    rows.id = 'tier-rows';
    var total = el('div', 'tiers__total');
    var totalNum = el('span', 'tiers__total-num', '');
    totalNum.id = 'total-remaining';
    var totalUnit = el('span', 'tiers__total-unit', ' 张');
    var totalRight = el('span', 'tiers__total-right');
    totalRight.appendChild(totalNum);
    totalRight.appendChild(totalUnit);
    total.appendChild(el('span', 'tiers__total-label', '合计余票'));
    total.appendChild(totalRight);
    byId.tiers.appendChild(rows);
    byId.tiers.appendChild(total);

    byId.organizer.appendChild(el('span', 'organizer__text', data.texts.organizerLeft));
    byId.organizer.appendChild(el('span', 'organizer__text', data.texts.organizerRight));

    data.layers.forEach(function (layer) {
      artboard.appendChild(byId[layer.id]);
    });
  }

  function layerById(list, id) {
    for (var i = 0; i < list.length; i++) {
      if (list[i].id === id) {
        return list[i];
      }
    }
    return null;
  }

  function buildGuides() {
    var guides = el('div', 'guides');
    guides.id = 'guides';
    guides.hidden = true;
    data.layers.forEach(function (layer) {
      var box = el('div', 'guide-box');
      box.dataset.layerId = layer.id;
      placeBox(box, layer.bbox);
      var name = el('span', 'guide-box__name', layer.name);
      // 图层名标签默认放在包围盒上沿外侧，不压图层里的文字；贴画板顶边的图层留在框内
      if (layer.bbox.y >= 18) {
        name.className = 'guide-box__name guide-box__name--above';
      }
      box.appendChild(name);
      guides.appendChild(box);
    });
    artboard.appendChild(guides);
    return guides;
  }

  function buildSessionButtons() {
    data.sessions.forEach(function (session) {
      var button = el('button', 'session-btn', session.label);
      button.type = 'button';
      button.dataset.session = session.id;
      button.addEventListener('click', function () {
        state.session = session.id;
        render();
      });
      sessionBox.appendChild(button);
    });
  }

  function render() {
    var session = sessionById(state.session);

    document.getElementById('title-tag').textContent = session.titleTag;
    document.getElementById('date-venue').textContent = session.dateVenue;

    var rows = document.getElementById('tier-rows');
    rows.textContent = '';
    session.tiers.forEach(function (tier) {
      var soldOut = tier.remaining === 0;
      var row = el('div', 'tier-row' + (soldOut ? ' is-soldout' : ''));
      row.dataset.tier = tier.tier;
      row.dataset.remaining = String(tier.remaining);
      row.dataset.soldout = soldOut ? 'true' : 'false';
      row.appendChild(el('span', 'tier-row__name', tier.tier));
      row.appendChild(el('span', 'tier-row__price', '¥' + tier.priceYuan));
      row.appendChild(el('span', 'tier-row__left', soldOut ? '售罄' : '余票 ' + tier.remaining + ' 张'));
      rows.appendChild(row);
    });
    document.getElementById('total-remaining').textContent = String(session.totalRemaining);

    var buttons = sessionBox.querySelectorAll('.session-btn');
    for (var i = 0; i < buttons.length; i++) {
      buttons[i].setAttribute('aria-pressed', buttons[i].dataset.session === session.id ? 'true' : 'false');
    }
  }

  artboard.style.width = data.artboard.width + 'px';
  artboard.style.height = data.artboard.height + 'px';
  buildLayers();
  var guides = buildGuides();
  buildSessionButtons();
  render();

  guideToggle.addEventListener('change', function () {
    guides.hidden = !guideToggle.checked;
  });

  window.__POSTER_READY__ = true;
})();
