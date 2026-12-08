(function () {
  'use strict';

  var snapshot = document.getElementById('market-state');
  var market = snapshot ? JSON.parse(snapshot.textContent) : {mine: [], saved: [], offers: []};
  var draftKey = 'swappi_draft_' + market.user;
  function readDraft() {
    try { return JSON.parse(localStorage.getItem(draftKey)); } catch (_) { return null; }
  }
  async function post(url, data) {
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
      return true;
    } catch (_) { toast('Connection failed. Try again.'); return false; }
  }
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
      offers: market.offers.filter(function (o) { return o.dir === 'received' && o.status === 'pending'; }).length
    };
    document.querySelectorAll('[data-badge]').forEach(function (b) {
      var n = counts[b.dataset.badge] || 0;
      b.textContent = n; b.hidden = !n;
    });
  }
  refreshBadges();

  /* Highlight the sidebar link that matches the current page and filter. */
  (function markActive() {
    var links = document.querySelectorAll('.side-nav .nav-link'), here = location.pathname + location.search;
    var filtered = /[?&](saved|cat)=/.test(location.search);
    links.forEach(function (a) {
      var href = a.getAttribute('href');
      var on = href.indexOf('?') > -1 ? href === here : href === location.pathname && !filtered;
      a.classList.toggle('active', on);
    });
  })();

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
  var profileBtn = $('profileBtn'), profileMenu = $('profileMenu');
  function closeProfileMenu() {
    if (!profileBtn || !profileMenu) return;
    profileMenu.hidden = true; profileBtn.setAttribute('aria-expanded', 'false');
  }
  if (profileBtn && profileMenu) {
    profileBtn.addEventListener('click', function () {
      profileMenu.hidden = !profileMenu.hidden;
      profileBtn.setAttribute('aria-expanded', String(!profileMenu.hidden));
    });
    document.addEventListener('click', function (e) {
      if (!profileMenu.hidden && !profileMenu.contains(e.target) && !profileBtn.contains(e.target)) closeProfileMenu();
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && !profileMenu.hidden) { closeProfileMenu(); profileBtn.focus(); }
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

  /* ---- discover hero: one item you could give, one you could get ---- */
  function renderSwapPair(others) {
    var give = market.mine.filter(function (x) { return x.type !== 'sale'; });
    var get = others.filter(function (x) { return x.type !== 'sale'; });
    var mineItem = give[0], theirItem = get[0], matched = false;
    give.some(function (me) {
      var have = tokens(me.title + ' ' + me.category), want = tokens(me.looking);
      return get.some(function (it) {
        if (!overlap(tokens(it.looking), have).length && !overlap(want, tokens(it.title + ' ' + it.category)).length) return false;
        mineItem = me; theirItem = it; matched = true;
        return true;
      });
    });
    function side(label, it) {
      return '<small>' + label + '</small><div class="swap-photo">' + thumbHTML(it) + '</div><b>' + esc(it.title) + '</b>';
    }
    var pair = document.querySelector('.swap-pair'), mark = pair.querySelector('.swap-mark');
    if (mineItem && theirItem) {
      $('swapGive').innerHTML = side('You give', mineItem);
      $('swapGet').innerHTML = side(matched ? 'You get' : 'Open to swaps', theirItem);
      return;
    }
    /* No swap to propose: recommend items. Others first (swappable, then with a photo), own listings last */
    function score(x) { return (x.type !== 'sale' ? 2 : 0) + (x.photo ? 1 : 0); }
    function best(list) { return list.slice().sort(function (a, b) { return score(b) - score(a); }); }
    var picks = best(others).concat(best(market.mine)).slice(0, 2);
    var slots = [$('swapGive'), $('swapGet')];
    picks.forEach(function (it, n) {
      var label = it.sellerId === market.user ? 'Your listing' : it.type === 'sale' ? 'For sale' : 'Open to swaps';
      slots[n].innerHTML = side(label, it);
    });
    mark.setAttribute('hidden', '');
    $('swapCta').hidden = true;
    pair.hidden = !picks.length;
    slots[1].hidden = picks.length < 2;
    pair.classList.add(picks.length < 2 ? 'single' : 'browse');
  }

  /* ---- discover page ---- */
  function initDiscover(createUrl) {
    var seed = JSON.parse($('seed-listings').textContent);
    var mine = market.mine;
    var all = mine.concat(seed);
    var params = new URLSearchParams(location.search);
    var state = { q: (params.get('q') || '').trim().toLowerCase(), saved: params.get('saved') === '1', cat: params.get('cat') || '', sort: 'new', all: false };
    var grid = $('grid'), search = $('search');
    renderSwapPair(seed);
    search.value = params.get('q') || '';

    function match(it) {
      if (state.saved && !isFav(it.id)) return false;
      if (state.cat && it.category !== state.cat) return false;
      if (state.q) {
        /* not it.looking: a top wanted in exchange for a bag is not a bag */
        var hay = (it.title + ' ' + it.category + ' ' + (it.desc || '')).toLowerCase();
        if (!state.q.split(/\s+/).every(function (word) { return hay.indexOf(word) > -1; })) return false;
      }
      return true;
    }

    var SORTS = {
      new: function (a, b) { return b.created - a.created; },
      low: function (a, b) { return (a.price == null ? Infinity : a.price) - (b.price == null ? Infinity : b.price); },
      high: function (a, b) { return (b.price == null ? -1 : b.price) - (a.price == null ? -1 : a.price); },
      rating: function (a, b) { return (b.rating || 0) - (a.rating || 0); }
    };

    function render() {
      var browsing = !!(state.q || state.cat || state.saved || state.all);
      var list = all.filter(match).sort(SORTS[state.sort]);
      document.querySelector('.swap-hero').hidden = browsing;
      $('sortBar').hidden = !browsing;
      $('seeAll').textContent = browsing ? 'Back to Discover' : 'See all';
      grid.innerHTML = list.map(function (it) {
        return '<div class="card-item" data-id="' + esc(it.id) + '" role="button" tabindex="0" aria-label="' + esc(it.title) + '">' +
          '<div class="thumb" style="background:' + esc(it.tone || 'var(--raised-2)') + '">' + thumbHTML(it) +
          '<button class="heart' + (isFav(it.id) ? ' on' : '') + '" data-heart="' + esc(it.id) + '" aria-label="Save">' + HEART + '</button></div>' +
          '<p class="cond">' + esc(it.grade) + '</p>' +
          '<h3>' + esc(it.title) + '</h3>' +
          '<p class="price">' + priceLabel(it) + '</p><p class="price-sub">' + esc(subLabel(it)) + '</p></div>';
      }).join('');
      $('empty').hidden = list.length > 0;
      $('emptyMsg').textContent = state.saved ? 'Heart an item to see it here.' : 'Try another search.';
      var count = list.length + ' item' + (list.length === 1 ? '' : 's');
      $('gridTitle').textContent = state.q ? 'Results for “' + state.q + '”' : state.saved ? 'Saved items'
        : state.cat ? state.cat : browsing ? 'All listings' : 'Latest listings';
      $('gridSub').textContent = browsing ? count + ' found' : 'On campus now';
    }

    $('seeAll').addEventListener('click', function () {
      var leaving = !$('sortBar').hidden;
      search.value = ''; state.q = ''; state.cat = ''; state.saved = false; state.all = !leaving;
      render();
    });
    $('sortBar').addEventListener('click', function (e) {
      var b = e.target.closest('[data-sort]'); if (!b) return;
      state.sort = b.dataset.sort;
      this.querySelectorAll('[data-sort]').forEach(function (x) { x.classList.toggle('on', x === b); });
      render();
    });
    var t; search.addEventListener('input', function (e) { clearTimeout(t); var v = e.target.value; t = setTimeout(function () { state.q = v.trim().toLowerCase(); render(); }, 120); });

    grid.addEventListener('click', async function (e) {
      var h = e.target.closest('[data-heart]');
      if (h) { e.stopPropagation(); var on = await toggleFav(h.dataset.heart); h.classList.toggle('on', on); refreshBadges(); if (state.saved) render(); return; }
      var c = e.target.closest('.card-item'); if (c) location.href = productUrl(c.dataset.id);
    });
    grid.addEventListener('keydown', function (e) {
      if ((e.key === 'Enter' || e.key === ' ') && e.target.classList.contains('card-item')) { e.preventDefault(); location.href = productUrl(e.target.dataset.id); }
    });

    render();
    // Coming back via the browser's back button can restore a stale page; redraw the grid.
    window.addEventListener('pageshow', function (e) { if (e.persisted) { all = market.mine.concat(seed); render(); } });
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
        if ($('chatForm') && ['pending', 'countered', 'accepted'].indexOf(data.status) === -1) location.reload();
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

    function draftData() { return { title: f.title.value, category: f.category.value, condition: f.condition.value, price: f.price.value, desc: f.desc.value, swap: f.swap.value, damage: $('damage').value, type: type, photos: photos }; }
    $('saveDraft').addEventListener('click', function () {
      try { localStorage.setItem(draftKey, JSON.stringify(draftData())); } catch (_) { toast('Draft could not be saved.'); }
    });
    var d = readDraft();
    if (d) {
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
        var values = {title: f.title.value.trim(), listing_type: type, category: f.category.value,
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
  var STATUS = { pending: 'Pending', accepted: 'Meetup set', declined: 'Declined', cancelled: 'Cancelled', completed: 'Completed' };

  function initOffers(discoverUrl) {
    var waiting = market.offers.some(function (o) { return o.dir === 'received' && o.status === 'pending'; });
    var tab = location.hash === '#closed' ? 'closed'
      : location.hash === '#received' || (location.hash !== '#sent' && waiting) ? 'received' : 'sent';
    /* Dead offers get their own tab so they never push live ones down */
    function bucket(o) { return ['declined', 'cancelled', 'withdrawn'].indexOf(o.status) > -1 ? 'closed' : o.dir; }
    document.querySelectorAll('#offerTabs button').forEach(function (button) { button.classList.toggle('on', button.dataset.v === tab); });
    function all() { return market.offers; }
    function stars(o) {
      var h = '<div class="stars" role="group" aria-label="Rate ' + esc(o.who) + '">';
      for (var i = 1; i <= 5; i++) h += '<button type="button" class="star' + (i <= o.rating ? ' on' : '') + '" data-rate="' + i + '" data-id="' + esc(o.id) + '" aria-label="' + i + ' star' + (i > 1 ? 's' : '') + '">★</button>';
      return h + '</div>';
    }
    /* After a trade: your review and theirs, side by side. The form only shows while writing. */
    function shown(stars, text) {
      var row = '';
      for (var i = 1; i <= 5; i++) row += '<span' + (i <= stars ? ' class="on"' : '') + '>★</span>';
      return '<p class="given" aria-label="' + stars + ' out of 5">' + row + '<b>' + stars + '.0</b></p>' +
        (text ? '<p>' + esc(text) + '</p>' : '<p class="muted small">No written comment</p>');
    }
    function reviewForm(o) {
      var done = o.rating && o.comment, who = esc(o.who);
      var mine = (done ? '<div class="review-view">' + shown(o.rating, o.comment) + '<button type="button" class="link" data-edit>Edit review</button></div>' : '') +
        '<div class="rate" data-stars="' + (o.rating || 0) + '"' + (done ? ' hidden' : '') + '>' + stars(o) +
        '<textarea class="review-text" rows="3" maxlength="300" aria-label="Your comment" placeholder="Was the item as described? Did they show up on time?">' + esc(o.comment) + '</textarea>' +
        '<div class="rate-buttons"><button type="button" class="btn btn-primary" data-review data-id="' + esc(o.id) + '">' + (done ? 'Save review' : 'Post review') + '</button>' +
        (done ? '<button type="button" class="btn btn-ghost" data-cancel>Cancel</button>' : '') + '</div></div>';
      var theirs = o.theirReview ? shown(o.theirReview.stars, o.theirReview.text) : '<p class="muted small">Not reviewed yet</p>';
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
        '<label class="small">Photo of the handover<input class="proof-photo" type="file" accept="image/*" capture="environment"></label>' +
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

    function actions(o) {
      var id = esc(o.id);
      if (o.status === 'pending') {
        return o.dir === 'sent'
          ? '<button class="btn btn-ghost" data-act="cancelled" data-id="' + id + '">Cancel offer</button>'
          : '<button class="btn btn-ghost" data-act="declined" data-id="' + id + '">Decline</button><button class="btn btn-primary" data-act="accepted" data-id="' + id + '">Accept</button>';
      }
      if (o.status === 'accepted') return (o.dir === 'sent' ? buyerCode(o) : sellerHandover(o)) + report(o);
      if (o.status === 'completed') return reviewForm(o) +
        (o.handover ? '<a class="link" href="' + esc(o.handover) + '" target="_blank" rel="noopener">View handover photo</a>' : '') + report(o);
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
          '<div><dt>Different traders</dt><dd>' + t.partners + '</dd></div>' +
          (school ? '<div><dt>Studies</dt><dd>' + esc(school) + '</dd></div>' : '') +
          '<div><dt>On Swappi since</dt><dd>' + esc(t.joined) + '</dd></div>' +
        '</dl>' + reviews +
        '<a class="link" href="/students/' + o.traderId + '/">View their shop and history</a></section>';
    }

    function render() {
      var list = all(), mine = list.filter(function (o) { return bucket(o) === tab; });
      $('countSent').textContent = list.filter(function (o) { return bucket(o) === 'sent'; }).length || '';
      $('countClosed').textContent = list.filter(function (o) { return bucket(o) === 'closed'; }).length || '';
      $('countReceived').textContent = list.filter(function (o) { return bucket(o) === 'received'; }).length || '';
      $('offerEmpty').hidden = mine.length > 0;
      $('offerList').innerHTML = mine.map(function (o) {
        var who = o.dir === 'sent' ? 'To ' : 'From ';
        var link = o.itemId != null ? '<a class="link" href="' + productUrl(o.itemId) + '">View item</a>' : '';
        return '<article class="offer-card">' +
          '<div class="thumb mini" style="background:' + esc(o.tone || 'var(--raised-2)') + '">' + (o.photo ? '<img src="' + esc(o.photo) + '" alt="">' : icon(o.category)) + '</div>' +
          '<div class="offer-main"><div class="offer-top"><h3>' + esc(o.title) + '</h3><span class="status ' + esc(o.status) + '">' + (STATUS[o.status] || esc(o.status)) + '</span></div>' +
          '<p class="small">' + who + '<strong>' + '<a href="/students/' + o.traderId + '/">' + esc(o.who) + '</a></strong> · ' + (o.kind === 'cash' ? 'Cash offer' : 'Swap offer') + '</p>' +
          '<p class="small muted">' + (bucket(o) === 'closed' ? '' : 'Meetup: ' + esc(o.spot) + ' · ') + new Date(o.ts).toLocaleDateString() + ' ' + link + '</p>' +
          (bucket(o) === 'closed'
            ? '<p class="small muted">' + (o.kind === 'cash' ? 'Offered ₱' + Number(o.value).toLocaleString() : 'Offered: ' + esc(o.value)) + '</p>'
            : '<div class="deal">' + offered(o) + trader(o) + '</div>') +
          '<div class="offer-actions">' + actions(o) + (['pending', 'countered', 'accepted'].indexOf(o.status) > -1
            ? '<a class="btn btn-ghost" href="/messages/' + esc(o.id) + '/">Message</a>'
            : '<a class="link" href="/messages/' + esc(o.id) + '/">View archived chat</a>') + '</div></div></article>';
      }).join('');
    }

    $('offerTabs').addEventListener('click', function (e) {
      var b = e.target.closest('button'); if (!b) return;
      tab = b.dataset.v;
      document.querySelectorAll('#offerTabs button').forEach(function (x) { x.classList.toggle('on', x === b); });
      render();
    });
    $('offerList').addEventListener('click', async function (e) {
      var star = e.target.closest('[data-rate]');
      if (star) {
        var box = star.closest('.rate');
        box.dataset.stars = star.dataset.rate;
        box.querySelectorAll('.star').forEach(function (s) { s.classList.toggle('on', +s.dataset.rate <= +star.dataset.rate); });
        return;
      }
      var toggle = e.target.closest('[data-edit], [data-cancel]');
      if (toggle) {
        if (toggle.hasAttribute('data-cancel')) { render(); return; }
        var card = toggle.closest('.deal-box');
        card.querySelector('.review-view').hidden = true;
        card.querySelector('.rate').hidden = false;
        card.querySelector('.review-text').focus();
        return;
      }
      var button = e.target.closest('[data-act], [data-review], [data-handover], [data-report]');
      if (!button) return;
      var data = {action: button.dataset.act};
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
      }
      button.disabled = true;
      if (await post('/market/offers/' + button.dataset.id + '/', data)) {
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
        return o.dir === 'sent' && String(o.itemId) === String(it.id) && o.value === me.title && o.status !== 'cancelled';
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
            '<strong>' + esc(it.title) + '</strong><small>' + esc(it.seller) + ' · ' + ratingLabel(it.rating) + '</small></div>' +
        '</div>' +
        '<p class="trade-why small"><span class="status ' + (both ? 'completed' : 'pending') + '">' + (both ? 'Two-way match' : 'One-way match') + '</span> ' + why + '</p>' +
        '<label class="small" for="tradeSpot"><strong>Meetup spot</strong></label>' +
        '<select id="tradeSpot"><option>Main Library steps</option><option>Student Center</option><option>Main Gate waiting shed</option><option>College canteen</option></select>' +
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
      var myHave = tokens(me.title + ' ' + me.category), myWant = tokens(me.looking);
      results = seed.map(function (it) {
        return { it: it, a: overlap(tokens(it.looking), myHave).length > 0, b: overlap(myWant, tokens(it.title + ' ' + it.category)).length > 0 };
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
    var seed = JSON.parse($('seed-listings').textContent);
    var all = market.mine.concat(seed);
    var box = $('savedList');

    function render() {
      var list = all.filter(function (it) { return isFav(it.id); });
      $('savedEmpty').hidden = list.length > 0;
      $('savedCount').textContent = list.length ? list.length + (list.length === 1 ? ' item' : ' items') : '';
      box.innerHTML = list.map(function (it) {
        var link = productUrl(it.id);
        return '<article class="saved-card">' +
          '<a class="thumb" href="' + link + '" style="background:' + esc(it.tone || 'var(--raised-2)') + '" aria-label="' + esc(it.title) + '">' + thumbHTML(it) + '</a>' +
          '<div class="saved-body">' +
            '<p class="cond">' + esc(it.grade) + '</p>' +
            '<h3><a href="' + link + '">' + esc(it.title) + '</a></h3>' +
            '<div><p class="price">' + priceLabel(it) + '</p><p class="price-sub">' + esc(subLabel(it)) + '</p></div>' +
            '<p class="small muted">' + esc(it.seller) + ' · ' + ratingLabel(it.rating) + '</p>' +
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
          '<p class="small"><strong>' + priceLabel(it) + '</strong> · ' + esc(it.condition) + ' · ' + esc(it.category) + '</p>' +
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

  window.Swappi = { initChat: initChat, initProduct: initProduct, initSaved: initSaved, initMyListings: initMyListings, initDiscover: initDiscover, initCreate: initCreate, initOffers: initOffers, initMatches: initMatches };
})();
