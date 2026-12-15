(function () {
  'use strict';

  var snapshot = document.getElementById('market-state');
  var market = snapshot ? JSON.parse(snapshot.textContent) : {mine: [], saved: [], offers: []};
  var draftKey = 'swappi_draft_' + market.user;
  function readDraft() {
    try { return JSON.parse(localStorage.getItem(draftKey)); } catch (_) { return null; }
  }
  async function post(url, data, readJson = false) {
    var body = data instanceof FormData ? data : new URLSearchParams(data);
    try {
      var response = await fetch(url, {method: 'POST', body: body, headers: {
        'X-CSRFToken': document.querySelector('[name=csrfmiddlewaretoken]').value
      }});
      if (!response.ok || response.redirected) {
        var error = await response.json().catch(function () { return {}; });
        toast(error.error || 'Could not save this change. Refresh and try again.');
        return false;
      }
      return readJson ? await response.json() : true;
    } catch (_) { toast('Connection failed. Try again.'); return false; }
  }
  document.addEventListener('click', async function (event) {
    var button = event.target.closest('[data-follow-url]');
    if (!button || button.disabled) return;
    var following = button.getAttribute('aria-pressed') === 'true';
    button.disabled = true;
    var result = await post(button.dataset.followUrl, {action: following ? 'unfollow' : 'follow'}, true);
    button.disabled = false;
    if (!result) return;
    button.setAttribute('aria-pressed', String(result.following));
    button.textContent = result.following ? 'Following' : 'Follow';
    if ($('followerCount')) $('followerCount').textContent = result.followers;
    toast(result.following ? 'Following this shop. You will get new listing alerts.' : 'Shop unfollowed.');
  });

  function ratingLabel(rating) { return rating == null ? 'No ratings yet' : '★ ' + Number(rating).toFixed(1); }

  var ICONS = {
    Clothing: '<svg viewBox="0 0 24 24"><path d="M8 3l-5 3 2 4 3-1v12h8V9l3 1 2-4-5-3a4 4 0 0 1-8 0z"/></svg>',
    Uniforms: '<svg viewBox="0 0 24 24"><path d="M8 3l-5 3 2 4 3-1v12h8V9l3 1 2-4-5-3a4 4 0 0 1-8 0z"/></svg>',
    Books: '<svg viewBox="0 0 24 24"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20V3H6.5A2.5 2.5 0 0 0 4 5.5zM20 17v4H6.5A2.5 2.5 0 0 1 4 18.5"/></svg>',
    Gadgets: '<svg viewBox="0 0 24 24"><rect x="5" y="2" width="14" height="20" rx="2"/><path d="M12 18h.01"/></svg>',
    Other: '<svg viewBox="0 0 24 24"><path d="M21 8l-9-5-9 5v8l9 5 9-5zM3 8l9 5 9-5M12 13v8"/></svg>'
  };
  function icon(cat) { return ICONS[cat] || ICONS.Other; }
  var HEART = '<svg viewBox="0 0 24 24"><path d="M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.7l-1-1.1a5.5 5.5 0 0 0-7.8 7.8l1 1.1L12 21l7.8-7.5 1-1.1a5.5 5.5 0 0 0 0-7.8z"/></svg>';

  function $(id) { return document.getElementById(id); }
  function esc(s) { var d = document.createElement('div'); d.textContent = s == null ? '' : s; return d.innerHTML.replace(/"/g, '&quot;').replace(/'/g, '&#39;'); }

  var toastTimer;
  function toast(msg) {
    var t = $('toast');
    if (!t) { t = document.createElement('div'); t.id = 'toast'; t.className = 'toast'; t.setAttribute('role', 'status'); document.body.appendChild(t); }
    t.textContent = msg; t.classList.add('show');
    clearTimeout(toastTimer); toastTimer = setTimeout(function () { t.classList.remove('show'); }, 2600);
  }

  /* ---- sidebar badges ---- */
  function refreshBadges() {
    var counts = {
      saved: market.saved.map(String).length,
      listings: market.mine.length,
      messages: market.unread,
      offers: market.offerCount || 0
    };
    document.querySelectorAll('[data-badge]').forEach(function (b) {
      var n = counts[b.dataset.badge] || 0;
      b.textContent = n; b.hidden = !n;
    });
  }
  refreshBadges();

  /* Highlight the sidebar link that matches the current page and filter. */
  function markActive() {
    var params = new URLSearchParams(location.search);
    document.querySelectorAll('.side-nav .nav-link').forEach(function (link) {
      var target = new URL(link.href);
      var active = target.pathname === location.pathname && target.searchParams.get('cat') === params.get('cat');
      link.classList.toggle('active', active);
      if (active) link.setAttribute('aria-current', 'page');
      else link.removeAttribute('aria-current');
    });
  }
  markActive();

  /* ---- presence: an open, visible tab keeps the student "online" ---- */
  if (snapshot) {
    var ping = function () { if (!document.hidden) fetch('/ping/').catch(function () {}); };
    setInterval(ping, 60000);
    document.addEventListener('visibilitychange', ping);
  }

  /* ---- shared behaviour ---- */
  /* Searching from any other page opens the results on Discover */
  if ($('search') && !$('browse')) $('search').addEventListener('keydown', function (e) {
    if (e.key === 'Enter' && this.value.trim()) location.href = '/discover/?q=' + encodeURIComponent(this.value.trim());
  });
  document.addEventListener('click', function (e) {
    var el = e.target.closest('[data-toast]');
    if (el) e.preventDefault();
  });
  var menuBtn = $('menuBtn'), sidebar = document.querySelector('.sidebar'), scrim = $('scrim');
  function setMenu(open) {
    sidebar.classList.toggle('open', open);
    scrim.classList.toggle('open', open);
    menuBtn.setAttribute('aria-expanded', String(open));
  }
  if (menuBtn) { menuBtn.addEventListener('click', function () { setMenu(!sidebar.classList.contains('open')); }); scrim.addEventListener('click', function () { setMenu(false); }); }
  document.addEventListener('keydown', function (event) {
    if (event.key === 'Escape' && sidebar && sidebar.classList.contains('open')) {
      setMenu(false);
      menuBtn.focus();
    }
  });
  function initDropdown(button, panel) {
    if (!button || !panel) return;
    function show(open) {
      panel.hidden = !open;
      button.setAttribute('aria-expanded', String(open));
    }
    button.addEventListener('click', function () { show(panel.hidden); });
    function dismiss(event) {
      if (!panel.hidden && !panel.contains(event.target) && !button.contains(event.target)) show(false);
    }
    document.addEventListener('click', dismiss);
    document.addEventListener('focusin', dismiss);
    document.addEventListener('keydown', function (event) {
      if (event.key === 'Escape' && !panel.hidden) {
        show(false);
        button.focus();
      }
    });
  }
  initDropdown($('profileBtn'), $('profileMenu'));
  initDropdown($('noticeBtn'), $('noticePanel'));

  var shopTabs = document.querySelector('.shop-tabs');
  if (shopTabs) {
    function showShopSection() {
      var section = location.hash === '#reviews' ? '#reviews' : '#listings';
      shopTabs.querySelectorAll('a').forEach(function (link) {
        if (link.hash === section) link.setAttribute('aria-current', 'page');
        else link.removeAttribute('aria-current');
      });
      document.querySelectorAll('.shop-section[data-section]').forEach(function (panel) {
        panel.hidden = '#' + panel.dataset.section !== section;
      });
    }
    showShopSection();
    window.addEventListener('hashchange', showShopSection);
    var filters = $('ratingFilters');
    var ratingToggle = $('ratingToggle');
    initDropdown(ratingToggle, filters);
    $('clearRating').addEventListener('click', function () {
      filters.querySelector('[data-rating=""]').click();
    });
    filters.addEventListener('click', function (event) {
      var selected = event.target.closest('button');
      if (!selected) return;
      filters.querySelectorAll('button').forEach(function (button) {
        button.setAttribute('aria-pressed', String(button === selected));
      });
      var rating = selected.dataset.rating;
      var visible = 0;
      document.querySelectorAll('.shop-entry[data-stars]').forEach(function (entry) {
        entry.hidden = Boolean(rating && entry.dataset.stars !== rating);
        if (!entry.hidden) visible++;
      });
      $('noReviews').hidden = visible > 0;
      $('reviewHeading').textContent = rating ? rating + '-star reviews' : 'Reviews';
      $('clearRating').hidden = !rating;
      if (!filters.hidden) ratingToggle.click();
      location.hash = 'reviews';
      showShopSection();
      $('reviewHeading').focus();
    });
  }

  /* ---- favourites / listings ---- */
  function favs() { return market.saved.map(String); }
  function isFav(id) { return favs().indexOf(String(id)) > -1; }
  async function toggleFav(id) {
    var on = !isFav(id);
    if (await post('/market/listings/' + id + '/save/', {saved: on})) {
      market.saved = favs().filter(function (value) { return value !== String(id); });
      if (on) market.saved.push(String(id));
    }
    return isFav(id);
  }
  function priceLabel(it) { return it.price ? '₱' + Number(it.price).toLocaleString() : 'Swap only'; }
  function subLabel(it) {
    if (it.type === 'trade') return it.looking ? 'Looking for ' + it.looking.toLowerCase().replace(/^an? /, 'a ') : 'Open to swaps';
    if (it.type === 'both') return 'Cash or swap';
    return 'Cash at meetup';
  }

  function productUrl(id) { return '/listings/' + encodeURIComponent(id) + '/'; }

  function thumbHTML(it) {
    var inner = it.photo ? '<img src="' + it.photo + '" alt="">' : icon(it.category);
    return inner;
  }

  function tradeMatch(me, item) {
    var have = tokens(me.title + ' ' + me.category);
    var offered = tokens(item.title + ' ' + item.category);
    var theirs = overlap(tokens(item.looking), have);
    var yours = overlap(tokens(me.looking), offered);
    return {
      it: item, a: theirs.length > 0, b: yours.length > 0,
      terms: Array.from(new Set(yours.concat(theirs)))
    };
  }

  function discoverPicks(others, mine) {
    function rotate(list) {
      if (list.length < 2) return list;
      var start = Math.floor(Math.random() * list.length);
      return list.slice(start).concat(list.slice(0, start));
    }
    var trades = rotate(mine.filter(function (item) { return item.type !== 'sale'; }));
    others = rotate(others);
    var available = others.filter(function (item) { return item.type !== 'sale'; });
    if (!trades.length || !available.length) {
      return others.map(function (item) { return {item: item, score: 0}; });
    }
    var matches = [];
    trades.forEach(function (me) {
      available.forEach(function (item) {
        var match = tradeMatch(me, item);
        var score = Number(match.a) + Number(match.b);
        if (score) matches.push({mine: me, item: item, score: score, terms: match.terms});
      });
    });
    if (matches.length) {
      var seen = new Set();
      return matches.sort(function (a, b) {
        return b.score - a.score || b.terms.length - a.terms.length;
      }).filter(function (pair) {
        if (seen.has(pair.item.id)) return false;
        seen.add(pair.item.id);
        return true;
      });
    }
    return available.map(function (item, index) {
      return {mine: trades[index % trades.length], item: item, score: 0};
    });
  }

  function renderDiscoverPicks(picks) {
    var hero = document.querySelector('.swap-hero');
    var pair = hero.querySelector('.swap-pair');
    var hasMatches = picks.length && picks[0].score > 0;
    $('swapCta').hidden = !hasMatches;
    hero.querySelector('.hero-picks').hidden = !picks.length;
    if (!picks.length) return;
    if (hasMatches) {
      hero.querySelector('h1').textContent = 'Trade matches for you';
    }
    var paired = Boolean(picks[0].mine);
    var count = paired || picks.length <= 2 ? 1 : 2;
    var index = 0;
    var reduced = window.matchMedia('(prefers-reduced-motion: reduce)');
    var picksArea = hero.querySelector('.hero-picks');
    var hover = window.matchMedia('(hover: hover)');
    pair.classList.toggle('browse', !paired);
    pair.classList.toggle('single', !paired && count === 1);

    function card(item, label) {
      return '<a class="swap-side" href="' + productUrl(item.id) + '"><small>' + label +
        '</small><div class="swap-photo">' + thumbHTML(item) + '</div><b>' + esc(item.title) + '</b></a>';
    }

    function draw(direction) {
      index = (index + direction + picks.length) % picks.length;
      var pick = picks[index];
      if (hasMatches) {
        var reason = pick.score === 2 ? 'Two-way match' : 'One-way match';
        hero.querySelector('p').textContent = reason + ' · Matched on ' + pick.terms.join(', ');
      }
      if (paired) {
        pair.innerHTML = card(pick.mine, 'You give') +
          '<svg class="swap-mark" viewBox="0 0 24 24" aria-hidden="true"><path d="M17 3l4 4-4 4M3 7h18M7 21l-4-4 4-4M21 17H3"/></svg>' +
          card(pick.item, pick.score ? 'You get' : 'Open to swaps');
      } else {
        var cards = [];
        for (var offset = 0; offset < count; offset++) {
          var item = picks[(index + offset) % picks.length].item;
          cards.push(card(item, item.type === 'sale' ? 'For sale' : 'Open to swaps'));
        }
        pair.innerHTML = cards.join('');
      }
      if (direction && !reduced.matches && pair.animate) {
        pair.animate([{opacity: 0.45, transform: 'translateX(' + direction * 10 + 'px)'},
          {opacity: 1, transform: 'translateX(0)'}], {duration: 180, easing: 'ease-out'});
      }
    }

    draw(0);
    if (picks.length <= count) return;
    hero.querySelector('.hero-controls').hidden = false;
    var timer;
    function restartRotation() {
      clearInterval(timer);
      if (reduced.matches) return;
      timer = setInterval(function () {
        if (document.hidden || hero.hidden || (hover.matches && picksArea.matches(':hover')) || picksArea.querySelector(':focus-visible')) return;
        draw(1);
      }, 3500);
    }
    function step(direction) {
      draw(direction);
      restartRotation();
    }
    var startTouch;
    pair.addEventListener('touchstart', function (event) {
      startTouch = event.touches.length === 1 ? event.touches[0] : null;
    }, {passive: true});
    pair.addEventListener('touchend', function (event) {
      if (!startTouch) return;
      var end = event.changedTouches[0];
      var dx = end.clientX - startTouch.clientX;
      var dy = end.clientY - startTouch.clientY;
      startTouch = null;
      if (Math.abs(dx) > 40 && Math.abs(dx) > Math.abs(dy)) step(dx < 0 ? 1 : -1);
    });
    $('prevPick').addEventListener('click', function () { step(-1); });
    $('nextPick').addEventListener('click', function () { step(1); });
    restartRotation();
  }

  function renderProductGrid(grid, list, showSeller) {
    grid.innerHTML = list.map(function (it) {
      var saved = isFav(it.id);
      return '<article class="card-item">' +
        '<a href="' + productUrl(it.id) + '">' +
        '<div class="thumb">' + thumbHTML(it) + '</div>' +
        '<div class="item-copy"><p class="cond">' + esc(it.category) + ' · ' + esc(it.grade) + '</p>' +
        (showSeller ? '<p class="small muted">' + esc(it.seller) + '</p>' : '') +
        '<h3>' + esc(it.title) + '</h3>' +
        '<p class="item-price">' + priceLabel(it) + (it.type === 'both' ? '<small> or swap</small>' : '') + '</p>' +
        '<p class="item-place"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 10c0 5-8 12-8 12S4 15 4 10a8 8 0 1 1 16 0Z"/><circle cx="12" cy="10" r="3"/></svg>' + esc(it.spot) + '</p></div></a>' +
        '<button class="heart' + (saved ? ' on' : '') + '" data-heart="' + esc(it.id) + '" aria-pressed="' + saved + '" aria-label="Save ' + esc(it.title) + '">' + HEART + '</button></article>';
    }).join('');
  }

  function bindGridHearts(grid, onChange) {
    grid.addEventListener('click', async function (event) {
      var heart = event.target.closest('[data-heart]');
      if (!heart || heart.disabled) return;
      heart.disabled = true;
      var on = await toggleFav(heart.dataset.heart);
      heart.disabled = false;
      heart.classList.toggle('on', on);
      heart.setAttribute('aria-pressed', String(on));
      refreshBadges();
      if (onChange) onChange();
    });
  }

  function initFollowing() {
    var grid = $('grid'), filter = $('shopFilter');
    var listings = JSON.parse($('seed-listings').textContent);
    function render() {
      var items = listings.filter(function (item) {
        return !filter.value || String(item.sellerId) === filter.value;
      });
      renderProductGrid(grid, items, true);
      $('followingEmpty').hidden = items.length > 0;
      $('followingCount').textContent = items.length + (items.length === 1 ? ' active listing' : ' active listings');
    }
    bindGridHearts(grid);
    filter.addEventListener('change', render);
    render();
    window.addEventListener('pageshow', function (event) { if (event.persisted) location.reload(); });
  }

  /* ---- discover page ---- */
  function initDiscover(createUrl) {
    var all = JSON.parse($('seed-listings').textContent);
    var params = new URLSearchParams(location.search);
    var category = $('categoryFilter'), spot = $('spotFilter'), sort = $('sortListings');
    var places = new Set(all.map(function (item) { return item.spot; }).filter(Boolean));
    places.forEach(function (place) { spot.add(new Option(place, place)); });
    category.value = params.get('cat') || '';
    spot.value = params.get('spot') || '';
    sort.value = params.get('sort') || 'new';
    if (!category.value) category.selectedIndex = 0;
    if (!spot.value) spot.selectedIndex = 0;
    if (!sort.value) sort.selectedIndex = 0;
    var state = {q: '', saved: params.get('saved') === '1', cat: '', spot: ''};
    var recommendations = discoverPicks(all, market.mine);
    var scores = new Map();
    recommendations.forEach(function (pick) {
      if (!scores.has(pick.item.id)) scores.set(pick.item.id, pick.score);
    });
    var grid = $('grid'), search = $('search');
    renderDiscoverPicks(recommendations);
    search.value = params.get('q') || '';

    var shops = $('shopResults'), products = $('productResults');
    var preferredTab = params.get('tab'), shopRequest;
    function showResults(showShops) {
      products.hidden = showShops;
      shops.hidden = !showShops;
      $('productsTab').setAttribute('aria-pressed', String(!showShops));
      $('shopsTab').setAttribute('aria-pressed', String(showShops));
      var url = new URL(location.href);
      if (state.q && preferredTab) url.searchParams.set('tab', preferredTab);
      else url.searchParams.delete('tab');
      history.replaceState(null, '', url);
    }
    $('productsTab').onclick = function () { preferredTab = 'products'; showResults(false); };
    $('shopsTab').onclick = function () { preferredTab = 'shops'; showResults(true); };

    async function findShops(page, productCount) {
      if (shopRequest) shopRequest.abort();
      $('searchSwitch').hidden = !state.q;
      $('productsTab').querySelector('span').textContent = productCount;
      var count = $('shopsTab').querySelector('span');
      count.textContent = '';
      if (!state.q) preferredTab = null;
      showResults(preferredTab === 'shops');
      if (!state.q) { shops.replaceChildren(); return; }
      shops.textContent = 'Searching shops...';
      shopRequest = new AbortController();
      var signal = shopRequest.signal;
      try {
        var query = new URLSearchParams({q: state.q, page: page});
        var response = await fetch(shops.dataset.url + '?' + query, {signal: signal});
        if (!response.ok || response.redirected) throw new Error();
        var data = await response.json();
        if (signal.aborted) return;
        count.textContent = data.count;
        shops.innerHTML = data.html;
        if (!preferredTab && !productCount && data.count) showResults(true);
        if (page > 1) $('searchSwitch').scrollIntoView({block: 'nearest'});
      } catch (error) {
        if (!signal.aborted) shops.textContent = 'Could not load shops. Refresh and try again.';
      }
    }
    shops.addEventListener('click', function (event) {
      var next = event.target.closest('[data-page]');
      if (next) findShops(Number(next.dataset.page), $('productsTab').querySelector('span').textContent);
    });

    function match(it) {
      if (state.saved && !isFav(it.id)) return false;
      if (state.cat && it.category !== state.cat) return false;
      if (state.spot && it.spot !== state.spot) return false;
      if (state.q) {
        /* not it.looking: a top wanted in exchange for a bag is not a bag */
        var hay = (it.title + ' ' + it.category + ' ' + (it.desc || '')).toLowerCase();
        if (!state.q.split(/\s+/).every(function (word) { return hay.indexOf(word) > -1; })) return false;
      }
      return true;
    }

    function relevance(item) {
      var title = item.title.toLowerCase();
      var bonus = state.q && title.includes(state.q) ? 3 : 0;
      return bonus + (scores.get(item.id) || 0);
    }

    var SORTS = {
      relevant: function (a, b) { return relevance(b) - relevance(a) || b.created - a.created; },
      new: function (a, b) { return b.created - a.created; },
      low: function (a, b) { return (a.price == null ? Infinity : a.price) - (b.price == null ? Infinity : b.price); },
      high: function (a, b) { return (b.price == null ? -1 : b.price) - (a.price == null ? -1 : a.price); },
      rating: function (a, b) { return (b.rating || 0) - (a.rating || 0); }
    };

    function render() {
      state.q = search.value.trim().toLowerCase();
      state.cat = category.value;
      state.spot = spot.value;
      var browsing = !!(state.q || state.cat || state.saved || state.spot);
      var list = all.filter(match).sort(SORTS[sort.value]);
      document.querySelector('.swap-hero').hidden = browsing;
      $('resetBrowse').hidden = !browsing && sort.value === 'new';
      var url = new URL(location.href);
      ['q', 'cat', 'spot', 'sort', 'saved'].forEach(function (key) { url.searchParams.delete(key); });
      if (state.q) url.searchParams.set('q', search.value.trim());
      if (state.cat) url.searchParams.set('cat', state.cat);
      if (state.spot) url.searchParams.set('spot', state.spot);
      if (sort.value !== 'new') url.searchParams.set('sort', sort.value);
      if (state.saved) url.searchParams.set('saved', '1');
      history.replaceState(null, '', url);
      markActive();
      findShops(1, list.length);
      visibleProducts = list;
      renderProductGrid(grid, list.slice(0, 20), false);
      $('moreProducts').hidden = list.length <= 20;
      $('empty').hidden = list.length > 0;
      $('emptyMsg').textContent = state.saved ? 'Heart an item to see it here.' : 'Try another search.';
      if (!all.length && !state.saved && !state.q && !state.cat) {
        $('emptyMsg').textContent = 'Check back when other students post their items.';
      }
      var count = list.length + ' item' + (list.length === 1 ? '' : 's');
      $('gridTitle').textContent = state.q ? 'Results for “' + state.q + '”' : state.saved ? 'Saved items'
        : state.cat ? state.cat : browsing ? 'All listings' : 'Latest listings';
      if (!browsing && sort.value !== 'new') $('gridTitle').textContent = 'Campus listings';
      $('gridSub').textContent = count + (browsing ? ' found' : ' available');
    }

    var visibleProducts = [];
    $('moreProducts').addEventListener('click', function () {
      var end = grid.childElementCount + 20;
      renderProductGrid(grid, visibleProducts.slice(0, end), false);
      this.hidden = visibleProducts.length <= end;
    });
    $('resetBrowse').addEventListener('click', function () {
      search.value = category.value = spot.value = '';
      state.saved = false;
      sort.value = 'new';
      render();
    });
    [category, spot, sort].forEach(function (control) { control.addEventListener('change', render); });
    var timer;
    search.addEventListener('input', function () {
      clearTimeout(timer);
      timer = setTimeout(render, 120);
    });

    bindGridHearts(grid, function () { if (state.saved) render(); });

    render();
    // Coming back via the browser's back button can restore a stale page; redraw the grid.
    window.addEventListener('pageshow', function (e) { if (e.persisted) render(); });
  }

  /* ---- messages ---- */
  function initChat(offerId) {
    var log = $('chatLog'), last = 0, base = '/market/offers/' + offerId + '/';
    function add(list) {
      list.forEach(function (m) {
        if (m.id <= last) return;
        last = m.id;
        var row = document.createElement('div');
        row.className = 'bubble' + (m.mine ? ' mine' : '');
        row.innerHTML = '<p>' + esc(m.body) + '</p><small>' + esc(m.at) + '</small>';
        var empty = log.querySelector('.chat-none'); if (empty) empty.remove();
        log.appendChild(row);
        log.scrollTop = log.scrollHeight;
      });
    }
    add(JSON.parse($('chat-messages').textContent));
    if (!last) log.innerHTML = '<p class="muted small chat-none">No messages yet. Say hello and agree on a time.</p>';

    async function refresh() {
      if (document.hidden) return;
      try {
        var response = await fetch(base + 'messages/?after=' + last);
        if (!response.ok || response.redirected) return;
        var data = await response.json(), status = $('chatPresence');
        add(data.messages);
        if ($('chatForm') && (data.blocked || ['pending', 'countered', 'accepted'].indexOf(data.status) === -1)) location.reload();
        status.textContent = data.presence;
        status.classList.toggle('on', data.online);
      } catch (_) { /* offline: try again on the next tick */ }
    }
    setInterval(refresh, 4000);

    var form = $('chatForm');
    if (form) {
      form.addEventListener('submit', async function (e) {
        e.preventDefault();
        var input = $('chatInput'), body = input.value.trim(), button = form.querySelector('button');
        if (!body || button.disabled) return;
        button.disabled = true;
        if (await post(base + 'message/', {body: body})) { input.value = ''; await refresh(); }
        button.disabled = false;
        input.focus();
      });
      $('chatQuick').addEventListener('click', function (e) {
        var b = e.target.closest('button');
        if (b) { $('chatInput').value = b.textContent; $('chatInput').focus(); }
      });
    }
    document.querySelectorAll('.chat-offer [data-act]').forEach(function (b) {
      b.addEventListener('click', async function () {
        b.disabled = true;
        if (await post(base, {action: b.dataset.act})) location.reload(); else b.disabled = false;
      });
    });
  }

  /* ---- product page ---- */
  function initProduct(id, offersUrl) {
    var track = $('track'), thumbs = document.querySelectorAll('[data-slide]'), current = 0;
    function show(n) {
      var count = track.children.length;
      track.scrollTo({left: track.clientWidth * ((n + count) % count), behavior: 'smooth'});
    }
    track.addEventListener('scroll', function () {
      var n = Math.round(track.scrollLeft / track.clientWidth);
      if (n === current) return;
      current = n;
      thumbs.forEach(function (b, i) { b.classList.toggle('on', i === n); });
      track.querySelectorAll('video').forEach(function (v) { v.pause(); });
    });
    thumbs.forEach(function (b) { b.addEventListener('click', function () { show(+b.dataset.slide); }); });
    document.querySelectorAll('[data-step]').forEach(function (b) { b.addEventListener('click', function () { show(current + +b.dataset.step); }); });

    if (!$('offerOpen')) return;   /* own or unavailable listing */
    var base = '/market/listings/' + id + '/', kind, input = $('offerPhotoInput');
    $('saveBtn').addEventListener('click', async function () {
      var on = await toggleFav(id);
      this.textContent = on ? 'Saved' : 'Save'; this.setAttribute('aria-pressed', String(on)); refreshBadges();
    });
    function setKind(v) {
      kind = v;
      document.querySelectorAll('#offerType button').forEach(function (b) { b.classList.toggle('on', b.dataset.v === v); });
      $('offerCash').hidden = v !== 'cash'; $('offerSwap').hidden = v !== 'swap'; $('offerPhotoField').hidden = v !== 'swap';
    }
    setKind(document.querySelector('#offerType button').dataset.v);
    $('offerType').addEventListener('click', function (e) { var b = e.target.closest('button'); if (b) setKind(b.dataset.v); });
    $('offerOpen').addEventListener('click', function () { $('offerBox').hidden = false; $('actions').hidden = true; });
    input.addEventListener('change', function () {
      var file = this.files[0], preview = $('offerPhotoPreview');
      preview.hidden = !file;
      document.querySelector('.offer-photo-card').classList.toggle('has-photo', !!file);
      if (file) { preview.src = URL.createObjectURL(file); $('offerPhotoHint').textContent = file.name; $('offerPhotoErr').textContent = ''; }
    });
    $('offerSend').addEventListener('click', async function () {
      var value = (kind === 'cash' ? $('offerCash') : $('offerSwap')).value.trim();
      if (!value) { toast(kind === 'cash' ? 'Enter your offer.' : 'Say what you would swap.'); return; }
      if (kind === 'swap' && !input.files[0]) { $('offerPhotoErr').textContent = 'A photo of your swap item is required.'; return; }
      var payload = new FormData();
      payload.append('kind', kind); payload.append('value', value); payload.append('spot', $('offerSpot').value);
      if (kind === 'swap') payload.append('photo', input.files[0]);
      this.disabled = true;
      if (await post(base + 'offer/', payload)) location.href = offersUrl + '#sent';
      this.disabled = false;
    });
    $('reportOpen').addEventListener('click', function () { $('reportBox').hidden = false; this.hidden = true; });
    $('reportSend').addEventListener('click', async function () {
      if (!await post(base + 'report/', {reason: $('reportReason').value})) return;
      $('reportBox').hidden = true;
      toast('Report submitted.');
    });
  }

  /* ---- create listing page ---- */
  function initCreate(discoverUrl) {
    var photos = [];  // data URLs (resized)
    var type = 'sale';
    var MAX = 6;
    var f = { title: $('title'), category: $('category'), condition: $('condition'), price: $('price'), desc: $('desc'), swap: $('swapFor') };

    var prediction = '';
    var revision = 0;
    var suggestButton = $('suggestCategory'), suggestionStatus = $('suggestionStatus');
    function clearSuggestion() {
      revision++;
      prediction = '';
      suggestionStatus.textContent = '';
    }
    f.title.addEventListener('input', clearSuggestion);
    f.desc.addEventListener('input', clearSuggestion);
    f.category.addEventListener('change', function () {
      revision++;
      suggestionStatus.textContent = '';
    });
    suggestButton.addEventListener('click', async function () {
      var title = f.title.value.trim(), currentRevision = revision;
      if (title.length < 3) {
        suggestionStatus.textContent = 'Enter an item title first.';
        f.title.focus();
        return;
      }
      suggestButton.disabled = true;
      suggestionStatus.textContent = 'Checking category…';
      try {
        var response = await fetch(suggestButton.dataset.url, {
          method: 'POST',
          headers: {'X-CSRFToken': document.querySelector('[name=csrfmiddlewaretoken]').value},
          body: new URLSearchParams({title: title, description: f.desc.value.trim()})
        });
        if (!response.ok || response.redirected) throw new Error();
        var result = await response.json();
        if (revision !== currentRevision) return;
        prediction = result.prediction;
        if (result.category) f.category.value = result.category;
        suggestionStatus.textContent = result.category
          ? 'Suggested ' + result.name + '. You can change it below.'
          : 'No clear suggestion. Choose a category below.';
      } catch (_) {
        if (revision === currentRevision) suggestionStatus.textContent = 'Suggestion unavailable. Choose a category below.';
      } finally { suggestButton.disabled = false; }
    });

    function syncType() {
      document.querySelectorAll('#listType button').forEach(function (b) { b.classList.toggle('on', b.dataset.v === type); });
      $('priceField').hidden = type === 'trade';
      $('swapField').hidden = type === 'sale';
    }
    $('listType').addEventListener('click', function (e) { var b = e.target.closest('button'); if (b) { type = b.dataset.v; syncType(); } });

    function renderPhotos() {
      var grid = $('photoGrid'), add = $('addPhoto');
      grid.querySelectorAll('.ph').forEach(function (n) { n.remove(); });
      photos.forEach(function (src, i) {
        var d = document.createElement('div'); d.className = 'ph';
        d.innerHTML = '<img src="' + src + '" alt="Photo ' + (i + 1) + '">' + (i === 0 ? '<span class="cover">Cover</span>' : '') + '<button type="button" class="rm" data-i="' + i + '" aria-label="Remove photo">×</button>';
        grid.insertBefore(d, add);
      });
      add.hidden = photos.length >= MAX;
      $('photoCount').textContent = photos.length + ' of ' + MAX;
    }
    function resize(file, cb) {
      var r = new FileReader();
      r.onload = function () {
        var img = new Image();
        img.onload = function () {
          var s = Math.min(1, 480 / Math.max(img.width, img.height)), c = document.createElement('canvas');
          c.width = img.width * s; c.height = img.height * s; c.getContext('2d').drawImage(img, 0, 0, c.width, c.height);
          cb(c.toDataURL('image/jpeg', 0.75));
        };
        img.src = r.result;
      };
      r.readAsDataURL(file);
    }
    $('photoInput').addEventListener('change', function (e) {
      var files = Array.prototype.slice.call(e.target.files).filter(function (x) { return /^image\//.test(x.type); });
      var room = MAX - photos.length;
      files.slice(0, room).forEach(function (file) { resize(file, function (d) { photos.push(d); renderPhotos(); $('photoErr').textContent = ''; }); });
      e.target.value = '';
    });
    $('photoGrid').addEventListener('click', function (e) {
      var b = e.target.closest('.rm'); if (b) { photos.splice(+b.dataset.i, 1); renderPhotos(); }
    });

    function draftData() { return { spot: $('meetupSpot').value, title: f.title.value, category: f.category.value, condition: f.condition.value, price: f.price.value, desc: f.desc.value, swap: f.swap.value, damage: $('damage').value, type: type, photos: photos }; }
    $('saveDraft').addEventListener('click', function () {
      try { localStorage.setItem(draftKey, JSON.stringify(draftData())); toast('Draft saved on this device.'); } catch (_) { toast('Draft could not be saved.'); }
    });
    var d = readDraft();
    if (d) {
      if (d.spot) $('meetupSpot').value = d.spot;
      f.title.value = d.title || ''; f.category.value = d.category || ''; f.condition.value = d.condition || '';
      f.price.value = d.price || ''; f.desc.value = d.desc || ''; f.swap.value = d.swap || ''; type = d.type || 'sale'; photos = d.photos || [];
    }
    syncType(); renderPhotos();

    var damage = $('damage'), video = $('video'), clip = null;
    function syncCondition() {
      var option = f.condition.options[f.condition.selectedIndex];
      $('conditionHelp').textContent = (option && option.dataset.help) || '';
      $('damageField').hidden = f.condition.value !== 'damaged';
    }
    damage.value = (d && d.damage) || '';
    f.condition.addEventListener('change', syncCondition);
    syncCondition();
    video.addEventListener('change', function () {
      var file = this.files[0], preview = $('videoPreview');
      $('videoErr').textContent = '';
      if (file && file.size > 25 * 1024 * 1024) { $('videoErr').textContent = 'Choose a video under 25 MB.'; this.value = ''; file = null; }
      clip = file || null;
      preview.hidden = !clip;
      if (clip) preview.src = URL.createObjectURL(clip); else preview.removeAttribute('src');
    });

    function setErr(el, msg) {
      el.classList.toggle('invalid', !!msg);
      var s = el.closest('.field').querySelector('.error'); if (s) s.textContent = msg || '';
      return !msg;
    }
    $('listingForm').addEventListener('submit', async function (e) {
      e.preventDefault();
      var ok = true;
      ok = setErr(f.title, f.title.value.trim().length < 3 ? 'Give your item a title.' : '') && ok;
      ok = setErr(f.category, f.category.value ? '' : 'Choose a category.') && ok;
      ok = setErr(f.condition, f.condition.value ? '' : 'Choose a condition.') && ok;
      ok = setErr(damage, f.condition.value === 'damaged' && !damage.value.trim() ? 'Describe the damage.' : '') && ok;
      if (type !== 'trade') ok = setErr(f.price, +f.price.value > 0 ? '' : 'Enter a price.') && ok;
      ok = setErr(f.desc, f.desc.value.trim().length < 5 ? 'Add a short description.' : '') && ok;
      if (type !== 'sale') ok = setErr(f.swap, f.swap.value.trim() ? '' : 'Tell people what you want in return.') && ok;
      $('photoErr').textContent = photos.length ? '' : 'Add at least one photo.';
      if (!photos.length) ok = false;
      if (!ok) return;

      var submit = this.querySelector('[type=submit]');
      if (submit.disabled) return;
      submit.disabled = true;
      try {
        var payload = new FormData();
        var values = {meetup_spot: $('meetupSpot').value, title: f.title.value.trim(), listing_type: type, category: f.category.value,
          condition: f.condition.value, damage_note: damage.value.trim(), description: f.desc.value.trim(),
          price: type === 'trade' ? '' : f.price.value, trade_for: type === 'sale' ? '' : f.swap.value.trim()};
        if (prediction) payload.append('prediction', prediction);
        Object.keys(values).forEach(function (key) { payload.append(key, values[key]); });
        for (var photo of photos) {
          var blob = await (await fetch(photo)).blob();
          payload.append('photos', blob, 'listing.jpg');
        }
        if (clip) payload.append('video', clip, clip.name);
        if (await post('/market/publish/', payload)) {
          localStorage.removeItem(draftKey); location.href = discoverUrl;
        }
      } finally { submit.disabled = false; }
    });
  }

  /* ---- offers & meetups page ---- */
  var STATUS = { pending: 'Pending', accepted: 'Meetup set', declined: 'Declined', cancelled: 'Cancelled',
    completed: 'Completed', traded: 'Closed', withdrawn: 'Withdrawn', countered: 'Countered' };

  function initOffers(discoverUrl) {
    var emptyMessages = {
      sent: 'No active offers sent. Make an offer on a listing in Discover.',
      received: 'No active offers on your listings.',
      review: 'You have no trades waiting for a review.',
      completed: 'Trades appear here after you post your review.',
      closed: 'No closed offers yet.'
    };
    var tabs = document.querySelectorAll('#offerTabs button');
    var groups = {sent: [], received: [], review: [], completed: [], closed: []};
    market.offers.forEach(function (offer) { groups[offer.section].push(offer); });
    var requested = location.hash.slice(1);
    var tab = Object.hasOwn(groups, requested) ? requested :
      ['received', 'sent', 'review', 'completed', 'closed'].find(function (key) { return groups[key].length; }) || 'sent';
    function stars(o) {
      var h = '<div class="stars" role="group" aria-label="Rate ' + esc(o.who) + '">';
      for (var i = 1; i <= 5; i++) h += '<button type="button" class="star' + (i <= o.rating ? ' on' : '') + '" data-rate="' + i + '" data-id="' + esc(o.id) + '" aria-label="' + i + ' star' + (i > 1 ? 's' : '') + '">★</button>';
      return h + '</div>';
    }
    /* After a trade: your review and theirs, side by side. The form only shows while writing. */
    function shown(stars, text, photo) {
      var row = '';
      for (var i = 1; i <= 5; i++) row += '<span' + (i <= stars ? ' class="on"' : '') + '>★</span>';
      return '<p class="given" aria-label="' + stars + ' out of 5">' + row + '<b>' + stars + '.0</b></p>' +
        (text ? '<p>' + esc(text) + '</p>' : '<p class="muted small">No written comment</p>') +
        (photo ? '<a href="' + esc(photo) + '" target="_blank" rel="noopener"><img class="review-photo" src="' + esc(photo) + '" alt="Trade review photo"></a>' : '');
    }
    function reviewForm(o) {
      var who = esc(o.who);
      var mine = o.rating ? shown(o.rating, o.comment, o.reviewPhoto) : o.expired ? '<p>Review period ended.</p>' :
        '<div class="rate" data-stars="0">' + stars(o) +
        '<textarea class="review-text" rows="3" maxlength="300" aria-label="Your comment" placeholder="Was the item as described? Did they show up on time?">' + esc(o.comment) + '</textarea>' +
        '<label class="review-upload small">Public review photo (optional)' +
        '<input type="file" data-review-photo accept="image/jpeg,image/png,image/webp">' +
        '<small class="muted">JPEG, PNG or WebP up to 5 MB</small></label>' +
        '<img class="review-photo" alt="Review photo preview" hidden>' +
        '<button type="button" class="link" data-remove-photo hidden>Remove photo</button>' +
        '<p class="small muted">You cannot edit your review after posting. Submit by ' + esc(o.deadline) + '.</p>' +
        '<div class="rate-buttons"><button type="button" class="btn btn-primary" data-review data-id="' + esc(o.id) + '">Post review</button></div></div>';
      var theirs = o.theirReview ? shown(o.theirReview.stars, o.theirReview.text, o.theirReview.photo) : '<p class="muted small">' + (o.expired ? 'No public review.' : 'Reviews appear after both students post or the review period ends.') + '</p>';
      return '<div class="reviews"><section class="deal-box"><h4>Your review of ' + who + '</h4>' + mine + '</section>' +
        '<section class="deal-box"><h4>' + who + '’s review of you</h4>' + theirs + '</section></div>';
    }
    /* Proof of meeting: the buyer holds a code, the seller enters it with a photo */
    function buyerCode(o) {
      return '<section class="proof"><h4>Your meetup code</h4>' +
        '<p class="proof-code">' + esc(o.code) + '</p>' +
        '<p class="small">Show this to ' + esc(o.who) + ' only after you have checked the item in person. Do not send it in chat.</p>' +
        (o.codeLocked ? '<p class="small error">This code is locked after too many wrong tries.</p>' : '') +
        '<button type="button" class="link" data-act="new_code" data-id="' + esc(o.id) + '">Get a new code</button></section>';
    }
    function sellerHandover(o) {
      return '<section class="proof"><h4>Complete the trade at the meetup</h4>' +
        (o.codeLocked ? '<p class="small error">Too many wrong codes. Ask ' + esc(o.who) + ' to get a new one.</p>' : '') +
        '<label class="small">6-digit code from ' + esc(o.who) + '<input class="proof-input" inputmode="numeric" maxlength="6" autocomplete="off"></label>' +
        '<label class="small">Handover photo (required)<br><small>Show the exchanged items without faces or student IDs. Only admins can view this photo.</small><input class="proof-photo" type="file" accept="image/*" capture="environment"></label>' +
        '<button type="button" class="btn btn-primary" data-handover data-id="' + esc(o.id) + '">Complete trade</button></section>';
    }
    function report(o) {
      if (o.reported) return '<p class="small muted proof-note">Problem reported. Staff are reviewing it.</p>';
      return '<details class="problem"><summary>Report a problem</summary>' +
        '<select class="problem-reason" aria-label="What went wrong">' +
        '<option value="missed_meetup">Missed meetup</option><option value="not_as_described">Item not as described</option>' +
        '<option value="payment">Payment problem</option><option value="unsafe">Felt unsafe</option><option value="other">Other</option></select>' +
        '<textarea class="problem-details" rows="2" maxlength="500" aria-label="Details" placeholder="What happened?"></textarea>' +
        '<button type="button" class="btn btn-ghost" data-report data-id="' + esc(o.id) + '">Send to staff</button></details>';
    }

    function tradeButton(o, action, label) {
      return '<button type="button" class="btn btn-ghost" data-act="' + action + '" data-id="' + esc(o.id) + '">' + label + '</button>';
    }
    function arrangements(o) {
      var spots = JSON.parse($('meetup-spots').textContent).map(function (spot) {
        return '<option value="' + esc(spot[0]) + '"' + (spot[0] === o.spot ? ' selected' : '') + '>' + esc(spot[1]) + '</option>';
      }).join('');
      return '<div class="meet-tools">' +
        (o.proposal ? '<p>Proposed meetup: ' + esc(o.proposal) + '</p>' + (o.proposedByMe ? '<small>Waiting for confirmation</small>' :
          tradeButton(o, 'confirm_time', 'Confirm time and place') + tradeButton(o, 'reject_time', 'Decline proposal')) : '') +
        '<details><summary class="link">' + (o.scheduled ? 'Reschedule' : 'Plan meetup') + '</summary>' +
        '<label>Manila date and time<input type="datetime-local" name="time"></label><label>Location<select name="spot">' + spots + '</select></label>' +
        tradeButton(o, 'schedule', 'Propose meetup') + '</details>' +
        '<details><summary class="link">Cancel meetup</summary><label>Reason<input name="reason" maxlength="220"></label>' +
        tradeButton(o, 'cancelled', 'Cancel and release items') + '</details></div>';
    }
    function evidence(o) {
      var labels = {verified: 'Verified trade', pending: 'Handover awaiting staff review', flagged: 'Handover under review', retry: 'New handover photo requested'};
      return '<div class="meet-tools"><strong>' + esc(labels[o.evidence] || 'Completed') + '</strong>' +
        (o.evidence === 'retry' && o.dir === 'received' ? '<p>' + esc(o.evidenceNote) + '</p><label>Replacement handover photo<input type="file" accept="image/*"></label>' +
          tradeButton(o, 'resubmit', 'Send to staff') : '') + '</div>';
    }

    function actions(o) {
      var id = esc(o.id);
      if (o.status === 'pending' && (o.held || o.reconfirm || o.waiting)) {
        return (o.reconfirm && !o.held ? tradeButton(o, 'reconfirm', 'Confirm updated listing') : '') +
          (o.dir === 'sent' ? tradeButton(o, 'cancelled', 'Cancel offer') : tradeButton(o, 'declined', 'Decline'));
      }
      if (o.status === 'pending') {
        return o.dir === 'sent'
          ? '<button class="btn btn-ghost" data-act="cancelled" data-id="' + id + '">Cancel offer</button>'
          : '<button class="btn btn-ghost" data-act="declined" data-id="' + id + '">Decline</button><button class="btn btn-primary" data-act="accepted" data-id="' + id + '">Accept</button>';
      }
      if (o.status === 'accepted') return arrangements(o) + (o.dir === 'sent' ? buyerCode(o) : sellerHandover(o)) + report(o);
      if (o.status === 'completed') return evidence(o) + reviewForm(o) + report(o);
      return '';
    }

    /* What is on the table: the offered item with its photo, or the cash amount */
    function offered(o) {
      var head = '<h4>' + (o.dir === 'received' ? 'What they offer' : 'What you offered') + '</h4>';
      if (o.kind === 'cash') {
        return '<section class="deal-box">' + head + '<p><span class="price">₱' + Number(o.value).toLocaleString() + '</span></p>' +
          '<p class="small muted">Cash at meetup' + (o.askingPrice ? '. Asking price ₱' + Number(o.askingPrice).toLocaleString() : '') + '</p></section>';
      }
      var photo = o.itemPhoto
        ? '<a class="deal-photo" href="' + esc(o.itemPhoto) + '" target="_blank" rel="noopener" aria-label="Open full photo"><img src="' + esc(o.itemPhoto) + '" alt="' + esc(o.value) + '"></a>'
        : '<p class="small muted">No photo provided</p>';
      var link = o.itemId2 && o.dir === 'received' ? '<a class="link" href="' + productUrl(o.itemId2) + '">View full listing</a>' : '';
      return '<section class="deal-box">' + head + photo + '<strong>' + esc(o.value) + '</strong>' +
        (o.itemDetail ? '<p class="small">' + esc(o.itemDetail) + '</p>' : '') +
        (o.note ? '<p class="small">' + esc(o.note) + '</p>' : '') + link + '</section>';
    }
    /* Who is on the other side, so the student can judge whether to trust them */
    function trader(o) {
      var t = o.trader;
      var school = [t.course, t.college].filter(Boolean).join(', ');
      var reviews = t.reviews.map(function (r) {
        return '<blockquote class="small">“' + esc(r.text) + '”<cite>' + r.stars + ' / 5 from ' + esc(r.by) + '</cite></blockquote>';
      }).join('');
      return '<section class="deal-box"><h4>' + (o.dir === 'received' ? 'Who is offering' : 'Who you are dealing with') + '</h4>' +
        '<div class="profile-id"><span class="avatar lg">' + (t.avatar ? '<img src="' + esc(t.avatar) + '" alt="">' : esc(t.initial)) + '</span><strong>' + esc(o.who) + '</strong></div>' +
        '<span class="presence' + (t.online ? ' on' : '') + '">' + esc(t.presence) + '</span>' +
        '<p><span class="status ' + (t.verified ? 'completed' : 'pending') + '">' + (t.verified ? 'Verified WMSU student' : 'Not verified yet') + '</span></p>' +
        '<dl class="trust">' +
          '<div><dt>Rating</dt><dd>' + (t.ratings ? '★ ' + Number(t.rating).toFixed(1) + ' from ' + t.ratings : 'No ratings yet') + '</dd></div>' +
          '<div><dt>Completed exchanges</dt><dd>' + t.exchanges + '</dd></div>' +
          '<div><dt>Followers</dt><dd>' + t.followers + '</dd></div>' +
          (school ? '<div><dt>Studies</dt><dd>' + esc(school) + '</dd></div>' : '') +
          '<div><dt>On Swappi since</dt><dd>' + esc(t.joined) + '</dd></div>' +
        '</dl>' + reviews +
        '<a class="link" href="/students/' + o.traderId + '/">View their shop</a></section>';
    }

    function render() {
      var query = $('offerSearch').value.trim().toLowerCase(), kind = $('offerFilter').value;
      filtered = groups[tab].filter(function (o) {
        return (!kind || o.kind === kind) && (o.title + ' ' + o.who + ' ' + o.value).toLowerCase().includes(query);
      });
      var mine = filtered;
      tabs.forEach(function (button) {
        var key = button.dataset.v;
        button.classList.toggle('on', key === tab);
        button.setAttribute('aria-pressed', String(key === tab));
        button.querySelector('.count').textContent = groups[key].length || '';
      });
      $('offerEmpty').textContent = query || kind ? 'No matching offers in this section.' : emptyMessages[tab];
      $('offerEmpty').hidden = mine.length > 0;
      $('offerList').replaceChildren();
      showMore();
    }

    function showMore() {
      var start = $('offerList').childElementCount;
      var mine = filtered;
      $('moreOffers').hidden = start + 10 >= mine.length;
      var cards = mine.slice(start, start + 10).map(function (o) {
        var who = o.dir === 'sent' ? 'To ' : 'From ';
        var link = !o.unavailable && o.itemId != null ? '<a class="link" href="' + productUrl(o.itemId) + '">View item</a>' : '';
        return '<article class="offer-card">' +
          '<div class="thumb mini" style="background:' + esc(o.tone || 'var(--raised-2)') + '">' + (o.photo ? '<img src="' + esc(o.photo) + '" alt="">' : icon(o.category)) + '</div>' +
          '<div class="offer-main"><div class="offer-top"><h3>' + esc(o.title) + '</h3><span class="status ' + esc(o.status) + '">' + (o.held ? 'On hold' : o.reconfirm ? 'Check changes' : o.waiting ? 'Awaiting confirmation' : STATUS[o.status] || esc(o.status)) + '</span></div>' +
          '<p class="small">' + who + '<strong>' + '<a href="/students/' + o.traderId + '/">' + esc(o.who) + '</a></strong> · ' + (o.kind === 'cash' ? 'Cash offer' : 'Swap offer') + '</p>' +
          '<p class="small muted">' + (o.section === 'closed' ? '' : esc(o.spot) + ' &middot; ') +
          (o.scheduled ? 'Meetup ' + esc(o.scheduled) : 'Offered ' + new Date(o.ts).toLocaleDateString()) + ' ' + link + '</p>' +
          (o.reason ? '<p class="small muted">' + esc(o.reason) + '</p>' : '') +
          (o.held ? '<p class="small muted">An item is reserved. This offer reopens if the other meetup is cancelled.</p>' : '') +
          (o.status === 'traded' ? '<p class="small muted">An item in this offer was traded with another student.</p>' : '') +
          '<details class="offer-details"><summary><span>' + (tab === 'review' ? 'Leave a review' : 'View details') + '</span><span>Hide details</span></summary>' +
          (o.section === 'closed' || o.status === 'completed'
            ? '<p class="small muted">' + (o.kind === 'cash' ? 'Offered ₱' + Number(o.value).toLocaleString() : 'Offered: ' + esc(o.value)) + '</p>'
            : '<div class="deal">' + offered(o) + trader(o) + '</div>') +
          '<div class="offer-actions">' + actions(o) + (['pending', 'countered', 'accepted'].indexOf(o.status) > -1
            ? '<a class="btn btn-ghost" href="/messages/' + esc(o.id) + '/">Message</a>'
            : '<a class="link" href="/messages/' + esc(o.id) + '/">View archived chat</a>') + '</div></details></div></article>';
      }).join('');
      $('offerList').insertAdjacentHTML('beforeend', cards);
    }

    var filtered = [];
    $('offerSearch').addEventListener('input', render);
    $('offerFilter').addEventListener('change', render);
    $('moreOffers').addEventListener('click', showMore);
    $('offerTabs').addEventListener('click', function (e) {
      var b = e.target.closest('button'); if (!b) return;
      tab = b.dataset.v;
      history.replaceState(null, '', '#' + tab);
      render();
    });
    $('offerList').addEventListener('change', function (e) {
      if (!e.target.matches('[data-review-photo]')) return;
      var file = e.target.files[0];
      var form = e.target.closest('.rate');
      var preview = form.querySelector('.review-photo');
      if (!file || file.size > 5 * 1024 * 1024) {
        e.target.value = '';
        preview.hidden = true;
        form.querySelector('[data-remove-photo]').hidden = true;
        if (file) toast('Choose a review photo up to 5 MB.');
        return;
      }
      var reader = new FileReader();
      reader.onload = function () {
        if (e.target.files[0] !== file) return;
        preview.src = reader.result;
        preview.hidden = false;
        form.querySelector('[data-remove-photo]').hidden = false;
      };
      reader.readAsDataURL(file);
    });
    $('offerList').addEventListener('click', async function (e) {
      var removePhoto = e.target.closest('button[data-remove-photo]');
      if (removePhoto) {
        var editor = removePhoto.closest('.rate');
        editor.querySelector('[data-review-photo]').value = '';
        editor.querySelector('.review-photo').hidden = true;
        removePhoto.hidden = true;
        return;
      }
      var star = e.target.closest('[data-rate]');
      if (star) {
        var box = star.closest('.rate');
        box.dataset.stars = star.dataset.rate;
        box.querySelectorAll('.star').forEach(function (s) { s.classList.toggle('on', +s.dataset.rate <= +star.dataset.rate); });
        return;
      }
      var button = e.target.closest('[data-act], [data-review], [data-handover], [data-report]');
      if (!button) return;
      var data = {action: button.dataset.act};
      var tool = button.closest('.meet-tools');
      if (data.action === 'schedule') {
        data.time = tool.querySelector('[name=time]').value;
        data.spot = tool.querySelector('[name=spot]').value;
      }
      if (tool && data.action === 'cancelled') data.reason = tool.querySelector('[name=reason]').value.trim();
      if (data.action === 'resubmit') {
        var replacement = tool.querySelector('input').files[0];
        if (!replacement) { toast('Choose a replacement photo.'); return; }
        data = new FormData();
        data.append('action', 'resubmit');
        data.append('photo', replacement);
      }
      if (button.hasAttribute('data-handover')) {
        var proof = button.closest('.proof'), code = proof.querySelector('.proof-input').value.trim(), shot = proof.querySelector('.proof-photo').files[0];
        if (code.length !== 6) { toast('Enter the 6-digit code.'); return; }
        if (!shot) { toast('Add a photo of the handover.'); return; }
        data = new FormData();
        data.append('action', 'completed'); data.append('code', code); data.append('photo', shot);
      }
      if (button.hasAttribute('data-report')) {
        var box2 = button.closest('.problem');
        data = {action: 'problem', reason: box2.querySelector('.problem-reason').value, details: box2.querySelector('.problem-details').value.trim()};
      }
      if (button.hasAttribute('data-review')) {
        var form = button.closest('.rate');
        data = {action: 'rate', stars: form.dataset.stars, comment: form.querySelector('.review-text').value.trim()};
        if (data.stars === '0') { toast('Pick a star rating.'); return; }
        if (data.comment.length < 5) { toast('Write a short comment about the exchange.'); return; }
        var upload = form.querySelector('[data-review-photo]').files[0];
        var payload = new FormData();
        payload.append('action', 'rate');
        payload.append('stars', data.stars);
        payload.append('comment', data.comment);
        if (upload) payload.append('review_photo', upload);
        data = payload;
      }
      button.disabled = true;
      if (await post('/market/offers/' + button.dataset.id + '/', data)) {
        if (data.action === 'cancelled' || data.action === 'declined') tab = 'closed';
        if (button.hasAttribute('data-handover')) tab = 'review';
        if (button.hasAttribute('data-review')) tab = 'completed';
        history.replaceState(null, '', '#' + tab); location.reload();
      } else { button.disabled = false; }
    });
    render();
  }

  /* ---- trade matches page ---- */
  var STOP = ['and', 'the', 'for', 'size', 'any', 'with', 'new', 'old'];
  function tokens(s) {
    return (s || '').toLowerCase().replace(/[^a-z\s]/g, ' ').split(/\s+/)
      .map(function (w) { return w.replace(/s$/, ''); })
      .filter(function (w) { return w.length > 2 && STOP.indexOf(w) === -1; });
  }
  function overlap(a, b) { return a.filter(function (w) { return b.indexOf(w) > -1; }); }

  function initMatches(discoverUrl, createUrl, offersUrl) {
    var seed = JSON.parse($('seed-listings').textContent).filter(function (x) { return x.type !== 'sale' && x.looking; });
    var mine = market.mine.filter(function (x) { return x.type !== 'sale' && x.looking; });
    var own = mine;
    var sel = $('matchItem');
    var openId = null;   // match currently expanded into a trade card
    var results = [];
    sel.innerHTML = own.map(function (o) { return '<option value="' + esc(o.id) + '">' + esc(o.title) +'</option>'; }).join('');

    function current() { return own.filter(function (o) { return String(o.id) === sel.value; })[0] || own[0]; }
    function sentOffer(me, it) {
      return market.offers.filter(function (o) {
        return o.dir === 'sent' && String(o.itemId) === String(it.id) && ['pending', 'countered', 'accepted'].includes(o.status);
      })[0];
    }
    function mini(x, fallbackTone) {
      return '<div class="thumb mini" style="background:' + esc(x.tone || fallbackTone) + '">' + thumbHTML(x) + '</div>';
    }

    function tradeCard(me, r) {
      var it = r.it, both = r.a && r.b;
      var why = both ? 'They want what you have and you want what they have.'
        : r.a ? 'They are looking for “' + esc(it.looking) + '”.' : 'You are looking for “' + esc(me.looking) + '”.';
      return '<article class="trade-card" data-id="' + esc(it.id) + '">' +
        '<header class="trade-head"><strong>Swap proposal</strong>' +
        '<button type="button" class="icon-btn" data-close aria-label="Close proposal"><svg viewBox="0 0 24 24"><path d="M18 6L6 18M6 6l12 12"/></svg></button></header>' +
        '<div class="trade-row">' +
          '<div class="trade-side"><span class="trade-label">You give</span>' + mini(me, '#e7dfe0') +
            '<strong>' + esc(me.title) + '</strong><small>' + esc(me.category) + '</small></div>' +
          '<div class="trade-arrow" aria-hidden="true"><svg viewBox="0 0 24 24"><path d="M17 3l4 4-4 4M3 7h18M7 21l-4-4 4-4M21 17H3"/></svg></div>' +
          '<div class="trade-side"><span class="trade-label">You get</span>' + mini(it, 'var(--raised-2)') +
            '<strong>' + esc(it.title) + '</strong><small>' + esc(it.seller) + ' · ' + esc(it.spot) + ' · ' + ratingLabel(it.rating) + '</small></div>' +
        '</div>' +
        '<p class="trade-why small"><span class="status ' + (both ? 'completed' : 'pending') + '">' + (both ? 'Two-way match' : 'One-way match') + '</span> ' + why + '</p>' +
        '<label class="small" for="tradeSpot"><strong>Meetup spot</strong></label>' +
        '<select id="tradeSpot">' + JSON.parse($('meetup-spots').textContent).map(function (spot) {
          return '<option value="' + esc(spot[0]) + '"' + (spot[0] === it.spot ? ' selected' : '') + '>' + esc(spot[1]) + '</option>';
        }).join('') + '</select>' +
        '<div class="actions"><button type="button" class="btn btn-ghost" data-close>Cancel</button>' +
        '<button type="button" class="btn btn-primary" data-send>Send swap offer</button></div>' +
        '</article>';
    }

    function matchCard(me, r) {
      var it = r.it, both = r.a && r.b, sent = sentOffer(me, it);
      var why = both ? 'Perfect swap: they want what you have, and you want what they have.'
        : r.a ? 'They are looking for “' + esc(it.looking) + '”, which fits your item.'
        : 'This matches what you want: ' + esc(me.looking) + '.';
      var action = sent
        ? '<span class="status accepted">Offer sent</span><a class="link" href="' + offersUrl + '">View in Offers &amp; meetups</a>'
        : '<button type="button" class="btn btn-primary" data-open="' + esc(it.id) + '">Offer a swap</button>';
      return '<article class="offer-card match-card">' + mini(it, 'var(--raised-2)') +
        '<div class="offer-main"><div class="offer-top"><h3>' + esc(it.title) + '</h3>' +
        '<span class="status ' + (both ? 'completed' : 'pending') + '">' + (both ? 'Two-way match' : 'One-way match') + '</span></div>' +
        '<p class="small muted">' + esc(it.seller) + ' · ' + esc(it.grade) + '</p>' +
        '<p class="small">' + why + '</p>' +
        '<div class="offer-actions">' + action + '</div></div></article>';
    }

    function render() {
      var me = current();
      if (!me) { $('matchEmpty').hidden = false; return; }
      results = seed.map(function (it) {
        return tradeMatch(me, it);
      }).filter(function (r) { return r.a || r.b; })
        .sort(function (x, y) { return (y.a + y.b) - (x.a + x.b); });

      $('matchEmpty').hidden = results.length > 0;
      $('matchList').innerHTML = results.map(function (r) {
        return String(r.it.id) === String(openId) ? tradeCard(me, r) : matchCard(me, r);
      }).join('');
    }

    sel.addEventListener('change', function () { openId = null; render(); });
    $('matchList').addEventListener('click', async function (e) {
      var o = e.target.closest('[data-open]');
      if (o) { openId = o.dataset.open; render(); var c = document.querySelector('.trade-card'); if (c) c.scrollIntoView({ behavior: 'smooth', block: 'nearest' }); return; }
      if (e.target.closest('[data-close]')) { openId = null; render(); return; }
      if (e.target.closest('[data-send]')) {
        var me = current(), r = results.filter(function (x) { return String(x.it.id) === String(openId); })[0];
        if (!r) return;
        if (!await post('/market/listings/' + r.it.id + '/offer/', {kind:'swap', swap_id:me.id, spot:$('tradeSpot').value})) return;
        market.offers.push({dir:'sent', itemId:r.it.id, value:me.title, status:'pending'});
        refreshBadges(); openId = null; render();
        toast('Swap offer sent to ' + r.it.seller + '.');
      }
    });
    render();
  }

  /* ---- saved items page ---- */
  function initSaved(discoverUrl) {
    var all = JSON.parse($('seed-listings').textContent);
    var box = $('savedList');

    function render() {
      var list = all.filter(function (it) { return isFav(it.id); });
      $('savedEmpty').hidden = list.length > 0;
      $('savedCount').textContent = list.length ? list.length + (list.length === 1 ? ' item' : ' items') : '';
      box.innerHTML = list.map(function (it) {
        if (it.status !== 'active') {
          return '<article class="saved-card"><div><strong>' + esc(it.title) + '</strong><p class="muted small">' +
            esc(({sold: 'Sold or traded', reserved: 'Reserved', expired: 'Expired'})[it.status] || 'Unavailable') +
            '</p><button class="link" data-unsave="' + esc(it.id) + '">Remove</button></div></article>';
        }
        var link = productUrl(it.id);
        return '<article class="saved-card">' +
          '<a class="thumb" href="' + link + '" style="background:' + esc(it.tone || 'var(--raised-2)') + '" aria-label="' + esc(it.title) + '">' + thumbHTML(it) + '</a>' +
          '<div class="saved-body">' +
            '<p class="cond">' + esc(it.grade) + '</p>' +
            '<h3><a href="' + link + '">' + esc(it.title) + '</a></h3>' +
            '<div><p class="price">' + priceLabel(it) + '</p><p class="price-sub">' + esc(subLabel(it)) + '</p></div>' +
            '<p class="small muted">' + esc(it.seller) + ' · ' + esc(it.spot) + ' · ' + ratingLabel(it.rating) + '</p>' +
            '<div class="saved-actions"><a class="btn btn-primary" href="' + link + '">View item</a>' +
            '<button type="button" class="btn btn-ghost" data-unsave="' + esc(it.id) + '">Remove</button></div>' +
          '</div></article>';
      }).join('');
    }
    box.addEventListener('click', async function (e) {
      var b = e.target.closest('[data-unsave]'); if (!b) return;
      await toggleFav(b.dataset.unsave); refreshBadges(); render();
    });
    render();
  }

  /* ---- my listings page ---- */
  function initMyListings() {
    var box = $('myList');
    function render() {
      var list = market.mine;
      $('myEmpty').hidden = list.length > 0;
      box.innerHTML = list.map(function (it) {
        var kind = it.type === 'trade' ? 'Swap only' : it.type === 'both' ? 'Cash or swap' : 'For sale';
        return '<article class="offer-card">' +
          '<div class="thumb mini" style="background:' + esc(it.tone || '#e7dfe0') + '">' + thumbHTML(it) + '</div>' +
          '<div class="offer-main"><div class="offer-top"><h3>' + esc(it.title) + '</h3><span class="status accepted">' + kind + '</span></div>' +
          '<p class="small"><strong>' + priceLabel(it) + '</strong> · ' + esc(it.condition) + ' · ' + esc(it.category) + ' · ' + esc(it.spot) + '</p>' +
          (it.looking ? '<p class="small muted">Looking for: ' + esc(it.looking) + '</p>' : '') +
          '<div class="offer-actions"><a class="btn btn-ghost" href="' + productUrl(it.id) + 'edit/">Edit</a><button class="btn btn-ghost" data-del="' + esc(it.id) + '">Delete listing</button></div></div></article>';
      }).join('');
      refreshBadges();
    }
    box.addEventListener('click', async function (e) {
      var d = e.target.closest('[data-del]'); if (!d) return;
      if (!await post('/market/listings/' + d.dataset.del + '/remove/', {})) return;
      market.mine = market.mine.filter(function (item) { return String(item.id) !== d.dataset.del; });
      toast('Listing deleted.'); render();
    });
    render();
  }

  window.Swappi = { initFollowing: initFollowing, initChat: initChat, initProduct: initProduct, initSaved: initSaved, initMyListings: initMyListings, initDiscover: initDiscover, initCreate: initCreate, initOffers: initOffers, initMatches: initMatches };
})();
