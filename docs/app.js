/* ATELIER 09 — Full-Stack High-Fashion Client */
const CAMPAIGNS = [
  { img: '/images/fashion_01.webp', kicker: 'CHAPTER 01 · AUTUMN / WINTER 2026', title: 'ARCHITECTURAL<br/>TAILORING', copy: 'Double-faced Italian virgin wool, sculptural shoulders, and quiet Parisian restraint.' },
  { img: '/images/fashion_06.webp', kicker: 'CHAPTER 02 · CAPSULE EDITION', title: 'RAW SAND<br/>MONOLITH', copy: 'Mongolian cashmere coats and structured leather pieces bathed in warm limestone light.' },
  { img: '/images/fashion_04.webp', kicker: 'CHAPTER 03 · EVENING ATELIER', title: 'NOCTURNE<br/>SILHOUETTES', copy: '22-momme bias-cut mulberry silk engineered for effortless fluid drape.' },
];

const st = {
  products: [],
  category: 'all',
  bag: JSON.parse(localStorage.getItem('a9_bag') || '[]'),
  wishlist: JSON.parse(localStorage.getItem('a9_wish') || '[]'),
  compare: [],
  recent: JSON.parse(localStorage.getItem('a9_recent') || '[]'),
  user: null,
};
const $ = (id) => document.getElementById(id);

async function api(url, opts = {}) {
  const res = await fetch(url, { headers: { 'Content-Type': 'application/json' }, credentials: 'include', ...opts });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || 'Request failed');
  return data;
}

function saveBag() { localStorage.setItem('a9_bag', JSON.stringify(st.bag)); renderBag(); }

async function loadCategories() {
  const { categories } = await api('/api/categories');
  const wrap = $('categoryPills');
  wrap.innerHTML = `<button class="a9-cat-pill active" data-cat="all">All</button>` +
    categories.map(c => `<button class="a9-cat-pill" data-cat="${c.slug}">${c.name}</button>`).join('');
  wrap.querySelectorAll('.a9-cat-pill').forEach(btn => {
    btn.onclick = () => {
      wrap.querySelectorAll('.a9-cat-pill').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      st.category = btn.dataset.cat;
      loadProducts();
    };
  });
}

async function loadProducts() {
  const p = new URLSearchParams({ sort: $('fSort').value });
  if (st.category !== 'all') p.set('category', st.category);
  if ($('fSize').value !== 'all') p.set('size', $('fSize').value);
  if ($('fColor').value !== 'all') p.set('color', $('fColor').value);
  if ($('fMaterial').value !== 'all') p.set('material', $('fMaterial').value);
  if ($('fInStock').checked) p.set('in_stock', 'true');
  if ($('fSearch').value.trim()) p.set('q', $('fSearch').value.trim());
  const data = await api(`/api/products?${p}`);
  st.products = data.products;
  renderCatalog();
}

function renderCatalog() {
  const grid = $('catalogGrid');
  if (!st.products.length) {
    grid.innerHTML = `<p style="grid-column:1/-1;text-align:center;padding:3rem;color:#666;">No pieces matched your active filters.</p>`;
    return;
  }
  grid.innerHTML = st.products.map(p => {
    const colors = [...new Map(p.variants.map(v => [v.color, v.color_hex])).entries()];
    const wished = st.wishlist.includes(p.id);
    return `
      <article class="a9-card">
        <div class="a9-media" onclick="openPDP('${p.slug}')">
          <img src="${p.image_url}" alt="${p.name}" loading="lazy" />
          <div class="a9-card-actions" onclick="event.stopPropagation()">
            <button class="a9-icon-btn" title="Wishlist" onclick="toggleWish(${p.id})">${wished ? '♥' : '♡'}</button>
            <button class="a9-icon-btn" title="Compare" onclick="toggleCompare(${p.id})">⇄</button>
          </div>
          <div class="a9-quick-bar">Quick View & Sizes</div>
        </div>
        <div class="a9-card-meta">
          <div class="a9-card-title">${p.name}</div>
          <div class="a9-card-mat">${p.material}</div>
          <div class="a9-price-row">
            ${p.sale_price ? `<span>$${p.sale_price.toFixed(0)}</span><span class="a9-strike">$${p.price.toFixed(0)}</span>` : `<span>$${p.price.toFixed(0)}</span>`}
          </div>
          <div class="a9-swatches">${colors.map(([c, hex]) => `<span class="a9-dot" title="${c}" style="background:${hex};"></span>`).join('')}</div>
        </div>
      </article>
    `;
  }).join('');
}

window.openPDP = async function (slug) {
  const { product: p, reviews } = await api(`/api/products/${slug}`);
  if (!st.recent.some(r => r.slug === p.slug)) {
    st.recent.unshift({ slug: p.slug, name: p.name, image_url: p.image_url, price: p.sale_price || p.price });
    st.recent = st.recent.slice(0, 4);
    localStorage.setItem('a9_recent', JSON.stringify(st.recent));
    renderRecent();
  }
  const colors = [...new Map(p.variants.map(v => [v.color, v.color_hex])).entries()];
  let selColor = colors[0][0];
  let selVariant = null;

  const renderModal = () => {
    const sizeVariants = p.variants.filter(v => v.color === selColor);
    if (!selVariant || selVariant.color !== selColor) {
      selVariant = sizeVariants.find(v => v.stock > 0) || sizeVariants[0];
    }
    $('pdpBody').innerHTML = `
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:2rem;align-items:start;">
        <div>
          <img id="pdpMainImg" src="${p.image_url}" alt="${p.name}" style="width:100%;aspect-ratio:3/4;object-fit:cover;cursor:zoom-in;" onclick="this.style.transform=this.style.transform?'':'scale(1.25)'" />
          <div style="display:flex;gap:0.5rem;margin-top:0.5rem;">
            ${p.gallery.map(g => `<img src="${g}" style="width:64px;height:80px;object-fit:cover;cursor:pointer;border:1px solid #ddd;" onclick="$('pdpMainImg').src='${g}'" />`).join('')}
          </div>
        </div>
        <div>
          <span class="a9-kicker-dark">${p.collection} · ${p.category_name}</span>
          <h2 style="font-size:1.85rem;margin-bottom:0.4rem;">${p.name}</h2>
          <div class="a9-price-row" style="font-size:1.15rem;margin-bottom:1rem;">
            ${p.sale_price ? `<span>$${p.sale_price.toFixed(2)}</span><span class="a9-strike">$${p.price.toFixed(2)}</span>` : `<span>$${p.price.toFixed(2)}</span>`}
          </div>
          <p style="font-size:0.86rem;color:#444;margin-bottom:1rem;">${p.description}</p>
          <div style="margin-bottom:1rem;">
            <strong style="font-size:0.75rem;text-transform:uppercase;letter-spacing:0.1em;">Color: ${selColor}</strong>
            <div style="display:flex;gap:0.5rem;margin-top:0.4rem;">
              ${colors.map(([c, hex]) => `<button data-pick-color="${c}" style="width:28px;height:28px;background:${hex};border:${c===selColor?'2px solid #000':'1px solid #ccc'};cursor:pointer;" title="${c}"></button>`).join('')}
            </div>
          </div>
          <div style="margin-bottom:1rem;">
            <strong style="font-size:0.75rem;text-transform:uppercase;letter-spacing:0.1em;">Size (${selVariant.stock > 0 ? `${selVariant.stock} in stock · SKU ${selVariant.sku}` : 'Out of Stock'})</strong>
            <div style="display:flex;gap:0.45rem;margin-top:0.45rem;flex-wrap:wrap;">
              ${sizeVariants.map(v => `<button class="a9-size-btn ${v.id===selVariant.id?'active':''}" data-pick-var="${v.id}" ${v.stock===0?'disabled':''}>${v.size}</button>`).join('')}
            </div>
          </div>
          <button class="a9-btn-black a9-full" id="btnAddBagPdp" ${selVariant.stock===0?'disabled':''}>Add to Bag</button>
          <div style="margin-top:1.25rem;font-size:0.8rem;color:#555;border-top:1px solid #eee;padding-top:0.85rem;">
            <p><strong>Material:</strong> ${p.material}</p>
            <p><strong>Care:</strong> ${p.care_instructions}</p>
            <p><strong>Delivery:</strong> ${p.delivery_eta} · Free 30-day returns</p>
          </div>
          <details style="margin-top:0.85rem;font-size:0.78rem;"><summary style="cursor:pointer;font-weight:600;">Size Guide (cm)</summary>
            <table class="a9-table"><tr><th>Size</th><th>Chest</th><th>Waist</th></tr><tr><td>XS</td><td>84–88</td><td>66–70</td></tr><tr><td>S</td><td>89–93</td><td>71–75</td></tr><tr><td>M</td><td>94–98</td><td>76–80</td></tr><tr><td>L</td><td>99–104</td><td>81–86</td></tr><tr><td>XL</td><td>105–110</td><td>87–92</td></tr></table>
          </details>
          ${reviews.length ? `<div style="margin-top:1rem;font-size:0.8rem;"><strong>Client Reviews (${reviews.length})</strong>${reviews.map(r => `<p style="margin-top:0.35rem;">"${r.comment}" — <em>${r.author_name}</em> (${'★'.repeat(r.rating)})</p>`).join('')}</div>` : ''}
        </div>
      </div>
    `;
    $('pdpBody').querySelectorAll('[data-pick-color]').forEach(b => b.onclick = () => { selColor = b.dataset.pickColor; selVariant = null; renderModal(); });
    $('pdpBody').querySelectorAll('[data-pick-var]').forEach(b => b.onclick = () => { selVariant = p.variants.find(v => v.id === Number(b.dataset.pickVar)); renderModal(); });
    $('btnAddBagPdp').onclick = () => {
      const existing = st.bag.find(x => x.variant_id === selVariant.id);
      if (existing) {
        if (existing.quantity < selVariant.stock) existing.quantity += 1;
      } else {
        st.bag.push({ variant_id: selVariant.id, product_id: p.id, name: p.name, color: selVariant.color, size: selVariant.size, price: p.sale_price || p.price, quantity: 1, max_stock: selVariant.stock });
      }
      saveBag();
      $('pdpModal').classList.add('hidden');
      $('bagDrawer').classList.remove('hidden');
    };
  };
  renderModal();
  $('pdpModal').classList.remove('hidden');
};

function renderBag() {
  $('bagCount').textContent = st.bag.reduce((s, i) => s + i.quantity, 0);
  const sub = st.bag.reduce((s, i) => s + i.price * i.quantity, 0);
  const rem = Math.max(0, 400 - sub);
  $('shipProgress').textContent = rem === 0 ? 'Complimentary Express Shipping Unlocked.' : `Add $${rem.toFixed(2)} more for Complimentary Express Shipping.`;
  if (!st.bag.length) {
    $('bagItems').innerHTML = `<p style="color:#666;">Your shopping bag is currently empty.</p>`;
    $('bagTotals').textContent = 'Subtotal: $0.00';
    return;
  }
  $('bagItems').innerHTML = st.bag.map((item, idx) => `
    <div style="display:flex;justify-content:space-between;border-bottom:1px solid #eee;padding-bottom:0.7rem;">
      <div><strong>${item.name}</strong><div style="font-size:0.76rem;color:#666;">${item.color} / Size ${item.size}</div></div>
      <div style="text-align:right;">
        <strong>$${(item.price * item.quantity).toFixed(2)}</strong>
        <div style="margin-top:0.25rem;"><button onclick="chgQty(${idx},-1)">−</button> ${item.quantity} <button onclick="chgQty(${idx},1)">+</button></div>
      </div>
    </div>
  `).join('');
  $('bagTotals').innerHTML = `<strong>Subtotal: $${sub.toFixed(2)}</strong>`;
}

window.chgQty = (idx, d) => {
  const it = st.bag[idx];
  it.quantity = Math.min(it.max_stock, it.quantity + d);
  if (it.quantity <= 0) st.bag.splice(idx, 1);
  saveBag();
};

window.toggleWish = async (pid) => {
  if (st.wishlist.includes(pid)) st.wishlist = st.wishlist.filter(x => x !== pid);
  else st.wishlist.push(pid);
  localStorage.setItem('a9_wish', JSON.stringify(st.wishlist));
  $('wishCount').textContent = st.wishlist.length;
  if (st.user) api(`/api/wishlist/${pid}`, { method: 'POST' }).catch(() => {});
  renderCatalog();
};

window.toggleCompare = (pid) => {
  if (st.compare.includes(pid)) st.compare = st.compare.filter(x => x !== pid);
  else if (st.compare.length < 3) st.compare.push(pid);
  $('compareCount').textContent = st.compare.length;
};

function renderRecent() {
  if (!st.recent.length) return;
  $('recentSection').classList.remove('hidden');
  $('recentRow').innerHTML = st.recent.map(r => `
    <div style="cursor:pointer;" onclick="openPDP('${r.slug}')">
      <img src="${r.image_url}" alt="${r.name}" style="width:100%;aspect-ratio:3/4;object-fit:cover;" />
      <div style="font-size:0.8rem;margin-top:0.35rem;">${r.name} — $${Number(r.price).toFixed(0)}</div>
    </div>
  `).join('');
}

async function checkAuth() {
  try {
    const { user } = await api('/api/auth/session');
    if (!user) throw new Error('unauthenticated');
    st.user = user;
    $('btnAuthOpen').textContent = `${user.name.split(' ')[0]} (Out)`;
    if (user.role === 'ADMIN' || user.role === 'STAFF') $('btnAdminOpen').classList.remove('hidden');
  } catch {
    st.user = null;
    $('btnAuthOpen').textContent = 'Account';
    $('btnAdminOpen').classList.add('hidden');
  }
}

async function loadAdmin() {
  const data = await api('/api/admin/dashboard');
  $('a9AdminBody').innerHTML = `
    <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:1rem;margin-bottom:1.25rem;">
      <div style="border:1px solid #ddd;padding:0.9rem;"><span>Revenue</span><strong style="display:block;font-size:1.5rem;">$${data.kpis.total_revenue.toFixed(2)}</strong></div>
      <div style="border:1px solid #ddd;padding:0.9rem;"><span>Orders</span><strong style="display:block;font-size:1.5rem;">${data.kpis.total_orders}</strong></div>
      <div style="border:1px solid #ddd;padding:0.9rem;"><span>Customers</span><strong style="display:block;font-size:1.5rem;">${data.kpis.total_customers}</strong></div>
      <div style="border:1px solid #ddd;padding:0.9rem;"><span>Low Stock SKUs</span><strong style="display:block;font-size:1.5rem;">${data.kpis.low_stock_skus}</strong></div>
    </div>
    <h4>Low Stock SKU Alerts (Per Color × Size)</h4>
    <table class="a9-table">
      <thead><tr><th>SKU</th><th>Product</th><th>Color / Size</th><th>Stock</th><th>Restock</th></tr></thead>
      <tbody>${data.low_stock_alerts.slice(0,8).map(v => `
        <tr><td>${v.sku}</td><td>${v.product_name}</td><td>${v.color} / ${v.size}</td><td><strong>${v.stock}</strong></td>
        <td><button class="a9-btn-outline" style="min-height:30px;padding:0.2rem 0.6rem;" onclick="restockSku(${v.id}, ${v.stock + 10})">+10</button></td></tr>
      `).join('')}</tbody>
    </table>
    <h4 style="margin-top:1.25rem;">Recent Orders</h4>
    <table class="a9-table">
      <thead><tr><th>Order #</th><th>Client</th><th>Method</th><th>Total</th><th>Status</th></tr></thead>
      <tbody>${data.recent_orders.map(o => `<tr><td>${o.order_number}</td><td>${o.customer_name}</td><td>${o.shipping_method}</td><td>$${Number(o.total_amount).toFixed(2)}</td><td>${o.status}</td></tr>`).join('')}</tbody>
    </table>
  `;
}

window.restockSku = async (vid, newStock) => {
  await api(`/api/admin/variants/${vid}/stock`, { method: 'PATCH', body: JSON.stringify({ stock: newStock }) });
  loadAdmin();
  loadProducts();
};

function bind() {
  $('btnMobNav').onclick = () => $('a9Nav').classList.toggle('open');
  $('btnBagOpen').onclick = () => $('bagDrawer').classList.remove('hidden');
  $('btnAdminOpen').onclick = () => { $('adminModal').classList.remove('hidden'); loadAdmin(); };
  $('btnAuthOpen').onclick = async () => {
    if (st.user) { await api('/api/auth/logout', { method: 'POST' }); checkAuth(); }
    else $('authModal').classList.remove('hidden');
  };
  $('btnCompareOpen').onclick = () => {
    const items = st.products.filter(p => st.compare.includes(p.id));
    $('compareBody').innerHTML = items.length
      ? `<table class="a9-table"><thead><tr><th>Piece</th><th>Price</th><th>Material</th><th>Collection</th></tr></thead><tbody>${items.map(i => `<tr><td>${i.name}</td><td>$${(i.sale_price||i.price).toFixed(2)}</td><td>${i.material}</td><td>${i.collection}</td></tr>`).join('')}</tbody></table>`
      : '<p>Click ⇄ on up to 3 products to compare.</p>';
    $('compareModal').classList.remove('hidden');
  };
  $('btnWishOpen').onclick = () => {
    const items = st.products.filter(p => st.wishlist.includes(p.id));
    $('wishBody').innerHTML = items.length ? items.map(i => `<div style="display:flex;justify-content:space-between;padding:0.5rem 0;border-bottom:1px solid #eee;"><span>${i.name}</span><button class="a9-text-btn" onclick="$('wishModal').classList.add('hidden');openPDP('${i.slug}')">View</button></div>`).join('') : '<p>No saved items yet.</p>';
    $('wishModal').classList.remove('hidden');
  };
  document.querySelectorAll('[data-close]').forEach(b => b.onclick = () => $(b.dataset.close).classList.add('hidden'));
  document.querySelectorAll('.camp-tab').forEach(b => {
    b.onclick = () => {
      document.querySelectorAll('.camp-tab').forEach(x => x.classList.remove('active'));
      b.classList.add('active');
      const c = CAMPAIGNS[Number(b.dataset.camp)];
      $('campaignImg').src = c.img; $('campaignKicker').textContent = c.kicker; $('campaignTitle').innerHTML = c.title; $('campaignCopy').textContent = c.copy;
    };
  });
  ['fSize','fColor','fMaterial','fSort','fInStock'].forEach(id => $(id).onchange = loadProducts);
  $('fSearch').oninput = loadProducts;

  document.querySelectorAll('[data-cat-jump]').forEach(a => a.onclick = () => { st.category = a.dataset.catJump; loadProducts(); });
  document.querySelectorAll('.a9-tab').forEach(t => t.onclick = () => {
    document.querySelectorAll('.a9-tab').forEach(x => x.classList.remove('active'));
    t.classList.add('active');
    $('a9LoginForm').classList.toggle('hidden', t.dataset.auth !== 'login');
    $('a9RegisterForm').classList.toggle('hidden', t.dataset.auth !== 'register');
  });
  $('a9LoginForm').onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    try { await api('/api/auth/login', { method: 'POST', body: JSON.stringify({ email: fd.get('email'), password: fd.get('password') }) }); $('authModal').classList.add('hidden'); checkAuth(); }
    catch (err) { $('a9AuthMsg').textContent = err.message; }
  };
  $('a9RegisterForm').onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    try { await api('/api/auth/register', { method: 'POST', body: JSON.stringify({ full_name: fd.get('full_name'), email: fd.get('email'), password: fd.get('password') }) }); $('authModal').classList.add('hidden'); checkAuth(); }
    catch (err) { $('a9AuthMsg').textContent = err.message; }
  };
  $('a9CheckoutForm').onsubmit = async (e) => {
    e.preventDefault();
    if (!st.bag.length) return;
    const fd = new FormData(e.target);
    try {
      const res = await api('/api/orders', {
        method: 'POST',
        body: JSON.stringify({
          customer_name: fd.get('customer_name'),
          customer_email: fd.get('customer_email'),
          shipping_address: fd.get('shipping_address'),
          shipping_method: fd.get('shipping_method'),
          coupon_code: $('a9Coupon').value || '',
          items: st.bag.map(i => ({ variant_id: i.variant_id, quantity: i.quantity })),
        }),
      });
      $('a9CheckoutMsg').textContent = `Order Confirmed: ${res.order.order_number} · Total $${res.order.total_amount.toFixed(2)}`;
      st.bag = []; saveBag(); e.target.reset(); loadProducts();
    } catch (err) { $('a9CheckoutMsg').textContent = err.message; }
  };
}

(async function init() {
  bind();
  $('wishCount').textContent = st.wishlist.length;
  renderBag();
  renderRecent();
  await Promise.all([loadCategories(), loadProducts(), checkAuth()]);
})();

// Session 2: Customer Order History, Live PDP Review Form & Mobile Quick-Bag
async function loadA9MyOrders() {
  const box = $('a9OrdersBody');
  if (!box) return;
  box.innerHTML = '<p style="font-size:0.85rem;">Loading...</p>';
  try {
    const res = await api('/api/orders/my');
    const orders = res.orders || [];
    if (!orders.length) {
      box.innerHTML = '<p style="font-size:0.85rem;color:#666;">No orders yet.</p>';
      return;
    }
    box.innerHTML = orders.map(o => `
      <div style="border:1px solid #e5e5e5;padding:0.8rem;margin-bottom:0.65rem;">
        <div style="display:flex;justify-content:space-between;font-weight:600;font-size:0.86rem;">
          <span>${o.order_number}</span>
          <span>$${Number(o.total).toFixed(2)}</span>
        </div>
        <div style="font-size:0.78rem;color:#555;margin-top:0.25rem;">
          Status: <strong>${o.status}</strong> · Shipping: ${o.shipping_method} · ${String(o.created_at || '').slice(0, 16)}
        </div>
      </div>
    `).join('');
  } catch (err) {
    box.innerHTML = `<p style="color:#b00020;font-size:0.85rem;">${err.message}</p>`;
  }
}

(function wireSession2Fashion() {
  const _origOpenPDP = window.openPDP;
  window.openPDP = async function (slug) {
    await _origOpenPDP(slug);
    const body = $('pdpBody');
    if (body && !$('pdpReviewForm')) {
      const { product: p } = await api(`/api/products/${slug}`);
      const wrap = document.createElement('div');
      wrap.style.cssText = 'margin-top:1.25rem;padding-top:1rem;border-top:1px solid #eee;';
      wrap.innerHTML = `
        <h4 style="font-size:0.8rem;letter-spacing:0.1em;text-transform:uppercase;margin-bottom:0.6rem;">Write a Client Review</h4>
        <form id="pdpReviewForm" class="a9-stack" style="gap:0.5rem;">
          <input type="text" name="author_name" placeholder="Your Name" required />
          <select name="rating">
            <option value="5">5 / 5 — Exceptional Fit & Fabric</option>
            <option value="4">4 / 5 — Very Good</option>
            <option value="3">3 / 5 — Satisfactory</option>
          </select>
          <textarea name="comment" rows="2" placeholder="Share fit, drape, or sizing notes..." required></textarea>
          <button type="submit" class="a9-btn-black">Publish Review</button>
          <div id="pdpReviewMsg" class="a9-msg"></div>
        </form>
      `;
      body.appendChild(wrap);
      $('pdpReviewForm').onsubmit = async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        try {
          await api('/api/reviews', {
            method: 'POST',
            body: JSON.stringify({
              product_id: p.id,
              author_name: fd.get('author_name'),
              rating: Number(fd.get('rating')),
              comment: fd.get('comment'),
            }),
          });
          $('pdpReviewMsg').textContent = 'Review published.';
          setTimeout(() => window.openPDP(slug), 500);
        } catch (err) {
          $('pdpReviewMsg').textContent = err.message;
        }
      };
    }
  };

  if (typeof renderBag === 'function') {
    const _rb = renderBag;
    renderBag = function () {
      _rb();
      const cnt = st.bag.reduce((s, i) => s + i.quantity, 0);
      const sub = st.bag.reduce((s, i) => s + i.unit_price * i.quantity, 0);
      if ($('a9MobCount')) $('a9MobCount').textContent = `Bag (${cnt})`;
      if ($('a9MobSub')) $('a9MobSub').textContent = `$${sub.toFixed(2)}`;
    };
    renderBag();
  }
  if (typeof checkAuth === 'function') {
    const _ca = checkAuth;
    checkAuth = async function () {
      await _ca();
      if ($('btnMyOrders')) $('btnMyOrders').classList.toggle('hidden', !st.user);
    };
  }
  if ($('btnMyOrders')) {
    $('btnMyOrders').onclick = () => {
      $('ordersModal').classList.remove('hidden');
      loadA9MyOrders();
    };
  }
  if ($('btnA9MobBag')) {
    $('btnA9MobBag').onclick = () => $('bagDrawer').classList.remove('hidden');
  }
})();
